# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «کار هرگز کوچک‌تر از لیبل ارسال نمی‌شود» — نسخهٔ ۱.۶۶.۱۲۰
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): ریشهٔ «خط‌چین فرضی است ولی روی کاغذ می‌بُرد».

گزارش صاحب پروژه: «خط‌چین باید کاملاً فرضی باشه اما اتفاقی که میفته برش میده
متن رو اگر لبش از خط چین بیرون بزنه» و سپس: «چاپ رو بفرست، مهم نباشه که
ابعادش چقدره یا از کادر بیرون زده یا نزده، خود کاربر اگر بخواد میاد کوچیکش
می‌کنه».

ریشه: **دو عدد مختلف** برای یک چیز. خط‌چینِ پیش‌نمایش از ناحیهٔ چاپیِ *رسانهٔ
درایور* می‌آمد، ولی خودِ کار با ابعادِ *تنظیمات* ارسال می‌شد. اگر لیبلِ واقعی
بزرگ‌تر از عددِ تنظیمات بود، هرچه بیرون از عددِ تنظیمات می‌افتاد روی کاغذ بریده
می‌شد — در حالی که داخل لیبل بود و روی صفحه هم دیده می‌شد.

این تست‌ها همان منطق واقعی را می‌سنجند: `job_paper_mm` (ابعاد ارسال)،
`printable_page_mm` (ناحیهٔ چاپی = خط‌چین) و خودِ `_print_label_impl`.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import printing         # noqa: E402
import position_bridge  # noqa: E402
import storage          # noqa: E402
import main_bridge      # noqa: E402


# ---------------------------------------------------------------- ابزار جعلی
CAPS_MEDIA_BIGGER = {
    "printable_px": (320, 160), "printable_mm": (40, 20),
    "physical_px": (320, 240), "physical_offset_px": (0, 0), "dpi": (203, 203),
}
"""رسانه ۴۰×۳۰mm است ولی ناحیهٔ چاپی ۴۰×۲۰mm (درایور حاشیهٔ ۱۰mm پایین می‌دهد)."""


def fake_dc(caps=None):
    caps = caps or {8: 320, 10: 160, 4: 40, 6: 20, 88: 203, 90: 203,
                    110: 320, 111: 240, 112: 0, 113: 0}
    dc = mock.Mock()
    dc.GetDeviceCaps.side_effect = lambda key: caps.get(key, 203)
    dc.GetTextExtent.return_value = (60, 20)
    return dc


def fake_win32():
    win = mock.Mock()
    win.GetDefaultPrinter.return_value = "POSTEK"
    win.GetPrinter.return_value = {"Status": 0, "Attributes": 0}
    win.OpenPrinter.return_value = mock.Mock()
    return win


class TestJobPaperCore(unittest.TestCase):
    """هستهٔ خالص: هیچ بُعدی کوچک نمی‌شود، هیچ عدد نامعتبری اثر نمی‌گذارد."""

    def test_media_wins_when_settings_are_smaller(self):
        self.assertEqual(printing.job_paper_mm_raw(36, 16, 40, 30), (40.0, 30.0))

    def test_settings_win_when_they_are_larger(self):
        self.assertEqual(printing.job_paper_mm_raw(50, 40, 40, 30), (50.0, 40.0))

    def test_each_dimension_is_decided_separately(self):
        # عرض از رسانه، ارتفاع از تنظیمات
        self.assertEqual(printing.job_paper_mm_raw(36, 40, 40, 30), (40.0, 40.0))

    def test_missing_media_keeps_settings(self):
        self.assertEqual(printing.job_paper_mm_raw(36, 16, None, None), (36.0, 16.0))

    def test_numbers_out_of_range_are_ignored(self):
        self.assertEqual(printing.job_paper_mm_raw(400, 0, 40, 30), (40.0, 30.0))

    def test_everything_missing_returns_none(self):
        self.assertEqual(printing.job_paper_mm_raw(None, None, None, None), (None, None))


class TestJobPaperFromDriver(unittest.TestCase):
    """`job_paper_mm` همان چیزی است که برای DEVMODE فرستاده می‌شود."""

    def test_media_size_is_reported_over_smaller_settings(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER):
            self.assertEqual(printing.job_paper_mm("POSTEK", 36, 16), (40.0, 30.0))

    def test_bigger_settings_are_kept(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER):
            self.assertEqual(printing.job_paper_mm("POSTEK", 60, 50), (60.0, 50.0))

    def test_no_driver_caps_returns_settings_unchanged(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=None):
            self.assertEqual(printing.job_paper_mm("POSTEK", 36, 16), (36.0, 16.0))

    def test_invalid_media_is_ignored(self):
        bad = dict(CAPS_MEDIA_BIGGER, physical_px=(0, 0))
        with mock.patch.object(printing, "get_physical_caps", return_value=bad):
            self.assertEqual(printing.job_paper_mm("POSTEK", 36, 16), (36.0, 16.0))


class TestPrintablePage(unittest.TestCase):
    """خط‌چین پیش‌نمایش = ناحیهٔ چاپیِ همان صفحه‌ای که ارسال می‌شود."""

    def test_smaller_settings_keep_the_driver_printable_area(self):
        # بدون تغییر نسبت به گذشته: تنظیمات ۳۶×۱۶، رسانه ۴۰×۳۰، ناحیهٔ چاپی ۴۰×۲۰
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER):
            page = printing.printable_page_mm("POSTEK", 36, 16)
        self.assertAlmostEqual(page[0], 40.0, places=1)
        self.assertAlmostEqual(page[1], 20.0, places=1)

    def test_bigger_settings_grow_the_page_but_keep_the_driver_margin(self):
        # تنظیمات ۶۰×۵۰ ← کار ۶۰×۵۰؛ حاشیهٔ درایور (۱۰mm) کماکان کم می‌شود
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER):
            page = printing.printable_page_mm("POSTEK", 60, 50)
        self.assertAlmostEqual(page[0], 60.0, places=1)
        self.assertAlmostEqual(page[1], 40.0, places=1)

    def test_no_caps_means_no_driver_page(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=None):
            self.assertIsNone(printing.printable_page_mm("POSTEK", 40, 20))

    def test_page_is_never_below_the_safe_minimum(self):
        tiny = {"printable_px": (16, 16), "printable_mm": (2, 2),
                "physical_px": (40, 40), "physical_offset_px": (0, 0), "dpi": (203, 203)}
        with mock.patch.object(printing, "get_physical_caps", return_value=tiny):
            page = printing.printable_page_mm("POSTEK", 5, 5)
        self.assertEqual(page, (5.0, 5.0))


class TestPrintJobUsesTheMedia(unittest.TestCase):
    """خودِ مسیر چاپ: ابعاد DEVMODE نباید کوچک‌تر از لیبل باشد."""

    def _run_print(self, settings):
        dc = fake_dc()
        ui = mock.Mock()
        ui.CreateDC.return_value = dc
        sent = {}

        def fake_devmode(printer_name, w, h):
            sent["paper"] = (w, h)
            return dc, None

        with mock.patch.object(printing, "_load_win32", return_value=(fake_win32(), ui, mock.Mock())), \
             mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER), \
             mock.patch.object(printing, "_create_dc_with_devmode", side_effect=fake_devmode), \
             mock.patch.object(printing, "check_printer_ready", return_value=(True, "ok", "")), \
             mock.patch.object(printing, "debug_log"):
            printing.print_label("POSTEK", "TEST", paper_width_mm=settings[0],
                                 paper_height_mm=settings[1])
        return sent.get("paper"), dc

    def test_small_settings_do_not_shrink_the_job(self):
        paper, _dc = self._run_print((36, 16))
        self.assertEqual(paper, (40.0, 30.0))

    def test_big_settings_are_sent_as_requested(self):
        paper, _dc = self._run_print((60, 50))
        self.assertEqual(paper, (60.0, 50.0))

    def test_job_is_actually_sent(self):
        _paper, dc = self._run_print((36, 16))
        self.assertTrue(dc.StartDoc.called, "StartDoc صدا زده نشد — کاری ارسال نشد")
        self.assertTrue(dc.StartPage.called)
        self.assertTrue(dc.EndDoc.called)


class TestPreviewMatchesTheJob(unittest.TestCase):
    """خط‌چین پیش‌نمایش و صفحهٔ کارِ چاپ باید یکی باشند (قانون ۱۳)."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "p.db")
        self.history = storage.PrintHistory(self.db)
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.bridge = position_bridge.PositionBridge(self.main)
        self.history.set_kv("paper_w_mm", "36")
        self.history.set_kv("paper_h_mm", "16")

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_page_is_the_driver_printable_area(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER), \
             mock.patch.object(printing, "detect_paper_mm", return_value=None):
            data = self.bridge.preview("pass")
        self.assertTrue(data["ok"], data.get("message"))
        self.assertAlmostEqual(data["page_w_mm"], 40.0, places=1)
        self.assertAlmostEqual(data["page_h_mm"], 20.0, places=1)

    def test_preview_page_and_job_agree(self):
        """هر چه خط‌چین نشان می‌دهد، همان هم به درایور می‌رود."""
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER), \
             mock.patch.object(printing, "detect_paper_mm", return_value=None):
            data = self.bridge.preview("pass")
            paper = printing.job_paper_mm("POSTEK", data["paper_w_mm"], data["paper_h_mm"])
            page = printing.printable_page_mm("POSTEK", data["paper_w_mm"], data["paper_h_mm"])
        # ابعاد کار = بزرگ‌ترینِ تنظیمات/رسانه و صفحهٔ چاپی = همان منهای حاشیهٔ درایور
        self.assertEqual(paper, (40.0, 30.0))
        self.assertAlmostEqual(page[0], data["page_w_mm"], places=2)
        self.assertAlmostEqual(page[1], data["page_h_mm"], places=2)

    def test_settings_paper_is_still_reported_to_the_ui(self):
        with mock.patch.object(printing, "get_physical_caps", return_value=CAPS_MEDIA_BIGGER), \
             mock.patch.object(printing, "detect_paper_mm", return_value=None):
            data = self.bridge.preview("pass")
        self.assertEqual((data["paper_w_mm"], data["paper_h_mm"]), (36.0, 16.0))


if __name__ == "__main__":
    unittest.main()
