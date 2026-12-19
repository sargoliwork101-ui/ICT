# -------------------------------------------------------------------
# Project: ICT Printer
# Module: گزارش درستِ خاموش/آفلاین بودن پرینتر (برگشتی‌های درایور)
# Version: 1.66.51
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از پیاده‌سازی بررسی آمادگی پرینتر نوشته شدند.

بازخورد صاحب پروژه: «وقتی پرینتر خاموشه هیچ گزارشی نمیده و نمیفهمه که هنوز
توی صفه و پرینت نشده؟ نباید برگشتی‌های پرینتر رو بررسی کنی؟ و گزارش درست‌تری
بدی که کاربر بدونه چشه؟»

قرارداد:
- وضعیت درایور (``Status`` از ``GetPrinter``) **پیش از ارسال** بررسی می‌شود؛
  آفلاین/خاموش/خطا/کاغذ تمام ← کار ارسال **نمی‌شود** و پیام فارسیِ «چرا» داده
  می‌شود (پرینتر آفلاینِ StartDoc-پذیر دیگر «چاپ شد» گزارش نمی‌گیرد).
- **پس از ارسال** هم برگشتی دوباره خوانده می‌شود؛ اگر آفلاین/ناموجود شده باشد،
  پیام صریح می‌گوید کار در صف ویندوز مانده و ممکن است بعداً چاپ شود.
- دلیل شکست به تاریخچه (جزئیات رویداد)، نوار وضعیت رابط Tk و جزئیات کارِ
  صف می‌رسد؛ بارِ ناموفقِ کار هم «ناموفق» گزارش می‌شود (قبلاً فقط تعداد).
- شکستِ خواندن وضعیت (بدون pywin32 یا دادهٔ غیرعددی) هرگز چاپ را متوقف نمی‌کند.

بدون پرینتر واقعی، بدون ویندوز، بدون اینترنت.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402

_TK_MODULES = ("tkinter", "tkinter.ttk", "tkinter.messagebox", "tkinter.filedialog",
               "tkinter.font", "tkinter.constants")
_saved_tk_modules = {name: sys.modules.get(name) for name in _TK_MODULES}
_test_tk_modules = helpers.fake_tkinter()
sys.modules.update(_test_tk_modules)
_test_tk = _test_tk_modules["tkinter"]

import config  # noqa: E402

_saved_app_modules = {name: sys.modules.get(name) for name in ("printer_app", "login", "fonts")}
for _mod in _saved_app_modules:
    sys.modules.pop(_mod, None)

import app_core  # noqa: E402
import printing  # noqa: E402
import storage  # noqa: E402
import printer_app  # noqa: E402

# GUI جعلی را فقط برای importِ printer_app استفاده می‌کنیم؛ نباید آن را به تست‌های دیگر نشت دهیم.
for _name, _module in _saved_tk_modules.items():
    if _module is None:
        sys.modules.pop(_name, None)
    else:
        sys.modules[_name] = _module
for _name, _module in _saved_app_modules.items():
    if _module is None:
        sys.modules.pop(_name, None)
    else:
        sys.modules[_name] = _module


# ------------------------------------------------------------ ابزارهای جعلی
def _fake_win32(status=0, attributes=0, open_error=None, get_states=None):
    """ماژول ``win32print`` جعلی با ثابت‌های ویندوز + Status قابل تنظیم."""
    win = mock.Mock()
    win.PRINTER_STATUS_OFFLINE = 0x00000800
    win.PRINTER_STATUS_ERROR = 0x00000002
    win.PRINTER_STATUS_BUSY = 0x00000001
    win.PRINTER_STATUS_OUT_OF_PAPER = 0x00002000
    win.PRINTER_STATUS_DOOR_OPEN = 0x00000004
    win.PRINTER_STATUS_NO_TONER = 0x00000400
    win.PRINTER_STATUS_PAPER_JAM = 0x00000008
    win.PRINTER_STATUS_PENDING_DELETION = 0x00000004
    win.PRINTER_ATTRIBUTE_WORK_OFFLINE = 0x00000040
    if open_error is not None:
        win.OpenPrinter.side_effect = open_error
    else:
        win.OpenPrinter.return_value = mock.Mock(name="handle")
    if get_states is not None:
        win.GetPrinter.side_effect = [
            {"Status": s, "Attributes": attributes} for s in get_states]
    else:
        win.GetPrinter.return_value = {"Status": status, "Attributes": attributes}
    win.GetDefaultPrinter.return_value = "P"
    return win


def _fake_ui_dc():
    """DC جعلی مثل test_print_consistency_regression (اعداد واقعی GetDeviceCaps)."""
    dc = mock.Mock()
    caps = {8: 320, 10: 160, 4: 40, 6: 20, 88: 203, 90: 203,
            110: 320, 111: 160, 112: 0, 113: 0}
    dc.GetDeviceCaps.side_effect = lambda key: caps.get(key, 203)
    dc.GetTextExtent.return_value = (60, 20)
    ui = mock.Mock()
    ui.CreateDC.return_value = dc
    return ui, dc


OFFLINE = 0x00000800


class TestCheckPrinterReady(unittest.TestCase):
    """برگشتی درایور: خروجی ``check_printer_ready`` — (ok, code, message)."""

    def test_ready_when_status_is_zero(self):
        with mock.patch.object(printing, "_load_win32",
                               return_value=(_fake_win32(0), mock.Mock(), mock.Mock())):
            ok, code, message = printing.check_printer_ready("P")
        self.assertTrue(ok)
        self.assertEqual(code, "ok")
        self.assertEqual(message, "")

    def test_offline_is_reported_in_persian(self):
        fake = _fake_win32(status=OFFLINE)
        with mock.patch.object(printing, "_load_win32",
                               return_value=(fake, mock.Mock(), mock.Mock())):
            ok, code, message = printing.check_printer_ready("P")
        self.assertFalse(ok)
        self.assertEqual(code, "offline")
        self.assertIn("آفلاین", message)
        fake.ClosePrinter.assert_called()

    def test_paper_out_is_reported(self):
        with mock.patch.object(printing, "_load_win32", return_value=(
                _fake_win32(status=0x00002000), mock.Mock(), mock.Mock())):
            ok, code, message = printing.check_printer_ready("P")
        self.assertFalse(ok)
        self.assertEqual(code, "out_of_paper")
        self.assertIn("کاغذ", message)

    def test_busy_alone_does_not_block_printing(self):
        # پرینتر مشغولِ کارِ دیگری است ← اسپولر خودش نوبت می‌دهد؛ خطا نیست
        with mock.patch.object(printing, "_load_win32", return_value=(
                _fake_win32(status=0x00000001), mock.Mock(), mock.Mock())):
            ok, code, _ = printing.check_printer_ready("P")
        self.assertTrue(ok, code)

    def test_open_failure_means_unavailable(self):
        fake = _fake_win32(open_error=RuntimeError("winspool: open failed"))
        with mock.patch.object(printing, "_load_win32",
                               return_value=(fake, mock.Mock(), mock.Mock())):
            ok, code, message = printing.check_printer_ready("P")
        self.assertFalse(ok)
        self.assertEqual(code, "unavailable")
        self.assertIn("در دسترس نیست", message)

    def test_unreadable_status_never_blocks(self):
        # دادهٔ غیرعددی/غیرمنتظره ← نمی‌توان قضاوت کرد؛ چاپ نباید متوقف شود
        garbage = mock.Mock()
        garbage.get.return_value = mock.Mock()   # int(Mock) ممکن نیست
        fake = _fake_win32()
        fake.GetPrinter.return_value = garbage
        with mock.patch.object(printing, "_load_win32",
                               return_value=(fake, mock.Mock(), mock.Mock())):
            ok, code, _ = printing.check_printer_ready("P")
        self.assertTrue(ok)
        self.assertEqual(code, "unknown")

    def test_missing_pywin32_never_blocks(self):
        with mock.patch.object(printing, "_load_win32",
                               side_effect=ImportError("No module named win32print")):
            ok, code, _ = printing.check_printer_ready("P")
        self.assertTrue(ok)
        self.assertEqual(code, "unknown")

    def test_work_offline_attribute_blocks(self):
        # تیک «کار بدون اتصال» خودِ ویندوز ← پرینتر عمداً چاپ نمی‌کند
        with mock.patch.object(printing, "_load_win32", return_value=(
                _fake_win32(status=0, attributes=0x00000040),
                mock.Mock(), mock.Mock())):
            ok, code, message = printing.check_printer_ready("P")
        self.assertFalse(ok)
        self.assertEqual(code, "offline")
        self.assertIn("Work offline", message)


class TestPrintLabelReadiness(unittest.TestCase):
    """``print_label``: بررسی قبل/بعد از ارسال به اسپولر."""

    def _run(self, win, ui, elements=True):
        kwargs = {"elements": [{"text": "PASS", "x_mm": 25}]} if elements else {}
        with mock.patch.object(printing, "_load_win32",
                               return_value=(win, ui, mock.Mock())), \
             mock.patch.object(printing, "debug_log"), \
             mock.patch.object(printing, "logger"), \
             mock.patch("label_elements.draw_elements_on_dc"):
            printing.print_label("P", "QC PASS", **kwargs)

    def test_offline_raises_before_anything_is_sent(self):
        win = _fake_win32(status=OFFLINE)
        ui, dc = _fake_ui_dc()
        with self.assertRaises(printing.PrinterNotReadyError) as ctx:
            self._run(win, ui)
        message = str(ctx.exception)
        self.assertIn("چاپ انجام نشد", message)
        self.assertIn("آفلاین", message)
        ui.CreateDC.assert_not_called()      # کار به اسپولر نرسید
        dc.StartDoc.assert_not_called()
        self.assertEqual(ctx.exception.code, "offline")

    def test_ready_printer_prints_normally(self):
        win = _fake_win32(status=0)
        ui, dc = _fake_ui_dc()
        self._run(win, ui)
        dc.StartDoc.assert_called()
        dc.EndDoc.assert_called()

    def test_offline_after_submit_reports_spool_caveat(self):
        # وضعیت پیش از ارسال سالم است، بعد از EndDoc آفلاین می‌شود:
        # کار در صف ویندوز مانده ← پیام باید صریح «ممکن است بعداً چاپ شود» بگوید
        win = _fake_win32(get_states=[0, OFFLINE])
        ui, dc = _fake_ui_dc()
        with self.assertRaises(printing.PrinterNotReadyError) as ctx:
            self._run(win, ui)
        message = str(ctx.exception)
        self.assertIn("صف", message)
        self.assertIn("ممکن است", message)
        dc.StartDoc.assert_called()          # این‌بار واقعاً ارسال شده

    def test_print_copies_wraps_not_ready_as_partial(self):
        module = mock.Mock()
        module.print_label.side_effect = printing.PrinterNotReadyError(
            "چاپ انجام نشد — پرینتر آفلاین است", code="offline")
        with self.assertRaises(printing.PartialPrintError) as ctx:
            printing.print_copies(module, "2", "P", "text")
        self.assertEqual(ctx.exception.completed, 0)
        self.assertIn("آفلاین", str(ctx.exception))


class TestFailureReasonReachesReports(unittest.TestCase):
    """دلیل شکست باید به تاریخچه، نوار وضعیت و جزئیات کارِ صف برسد."""

    def setUp(self):
        self._tk_before = {name: sys.modules.get(name) for name in _TK_MODULES}
        sys.modules.update(_test_tk_modules)
        self._saved_config = (config.DB_PATH, config.APP_DATA_DIR, config.LOGIN_REQUIRED)
        self.tmp = tempfile.mkdtemp(prefix="ict_ready_reports_")
        config.DB_PATH = os.path.join(self.tmp, "gui.db")
        config.APP_DATA_DIR = self.tmp
        config.LOGIN_REQUIRED = False
        self.db = os.path.join(self.tmp, "events.db")
        self.history = storage.PrintHistory(self.db)
        self.report = os.path.join(self.tmp, "pass.txt")
        helpers.copy_sample("pass_sample.txt", self.report, serial="SN-READY-1")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        config.DB_PATH, config.APP_DATA_DIR, config.LOGIN_REQUIRED = self._saved_config
        for name, module in self._tk_before.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def _process_with_offline_printer(self):
        module = mock.Mock()
        module.print_label.side_effect = printing.PrinterNotReadyError(
            "چاپ انجام نشد — پرینتر آفلاین است (خاموش یا کابل/شبکه قطع)",
            code="offline")
        return app_core.process_report(
            self.report, self.history, "POSTEK", "PASS {serial}", "FAIL {serial}",
            printer_module=module)

    def test_process_report_carries_reason_to_result_and_history(self):
        result, parsed = self._process_with_offline_printer()
        self.assertEqual(result, app_core.RESULT_FAILED)
        self.assertIn("آفلاین", parsed.get("print_error", ""))
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT result, detail FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
        self.assertEqual(row[0], app_core.RESULT_FAILED)
        self.assertIn("آفلاین", row[1])

    def test_after_process_shows_the_reason_in_status_line(self):
        root = _test_tk.Tk()
        app = printer_app.PrinterApp(root, username="admin", role="admin")
        app._after_process("failed", {
            "filename": "pass.txt",
            "print_error": "چاپ انجام نشد — پرینتر آفلاین است"})
        self.assertIn("آفلاین", app.var_status.get())
        self.assertIn("pass.txt", app.var_status.get())

    def test_after_process_shows_witness_detail_on_failure(self):
        root = _test_tk.Tk()
        app = printer_app.PrinterApp(root, username="admin", role="admin")
        app._after_process("failed", {
            "filename": "w.txt", "witness_code": "W1",
            "detail": "چاپ برگهٔ شاهد «W1» ناموفق بود: پرینتر آفلاین است"})
        self.assertIn("آفلاین", app.var_status.get())

    def test_after_process_survives_non_dict_payload(self):
        # قاعدهٔ دفاعی: هیچ نتیجه‌ای نباید نوار وضعیت را کرش بدهد
        root = _test_tk.Tk()
        app = printer_app.PrinterApp(root, username="admin", role="admin")
        app._after_process("witness", "جزئیاتِ متنی")
        self.assertTrue(app.var_status.get())

    def test_worker_failed_detail_carries_reason(self):
        root = _test_tk.Tk()
        app = printer_app.PrinterApp(root, username="admin", role="admin")
        with mock.patch.object(
                printing, "print_label",
                side_effect=printing.PrinterNotReadyError(
                    "چاپ انجام نشد — پرینتر آفلاین است", code="offline")):
            state, detail = app._worker_process(self.report)
        self.assertEqual(state, "failed")
        self.assertIn("آفلاین", detail)
        self.assertIn("pass.txt", detail)


if __name__ == "__main__":
    unittest.main(verbosity=2)
