# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «روش جدید — صف پایدار» در رابط Tk (پردازش/چاپ جدا از پایش)
# Version: 1.66.50
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از سیم‌کشی صف در `printer_app` نوشته شدند.

قرارداد (مورد۱ فایل `ایده ها/کارهای باقی‌مانده ICT Printer.md`):
- با روش «جدید» (پیش‌فرض)، رویداد پوشه فقط **سریع در صف پایدار ثبت** می‌شود؛
  پردازش و چاپ در کارگرِ جدا انجام می‌شوند تا پایشگر معطل چاپ نماند.
- روش «فعلی» (پردازش مستقیم) برای بازگشت اضطراری حفظ شده و رفتارش عوض نشده.
- هر خطا/نبودِ صف به پردازش مستقیم برمی‌گردد تا گزارشی گم نشود.
- امضای یکسان (تکرار رویداد) کار دوم نمی‌سازد ← چاپ تکراری ناخواسته نمی‌شود.
- توقف تمیز: کارگر می‌ایستد، کارهای pending برای اجرای بعدی در صف می‌مانند.

بدون پرینتر واقعی، بدون tkinter واقعی، بدون اینترنت.
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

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
import watch_bridge  # noqa: E402
import watch_job_queue  # noqa: E402

TMP_DATA = tempfile.mkdtemp(prefix="ict_tk_queue_")
_saved_app_modules = {name: sys.modules.get(name) for name in ("printer_app", "login", "fonts")}
for _mod in _saved_app_modules:
    sys.modules.pop(_mod, None)

import printer_app  # noqa: E402

# tkinter جعلی فقط برای import پنجرهٔ مورد تست است؛ به سایر ماژول‌های تست نشت نکند.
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


def _wait_until(predicate, timeout=5.0):
    """منتظر می‌ماند تا شرط برقرار شود (کارگر واقعیِ ترد است)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


class TkQueueBase(unittest.TestCase):
    def setUp(self):
        self._tk_before = {name: sys.modules.get(name) for name in _TK_MODULES}
        sys.modules.update(_test_tk_modules)
        self._saved_config = (config.DB_PATH, config.APP_DATA_DIR, config.LOGIN_REQUIRED)
        config.DB_PATH = os.path.join(TMP_DATA, "tk_queue.db")
        config.APP_DATA_DIR = TMP_DATA
        config.LOGIN_REQUIRED = False
        self.tk = _test_tk
        self.root = _test_tk.Tk()
        # صف بین تست‌های همین فایل مشترک است ← هر تست با صفِ تمیز شروع می‌کند
        # (در پایانِ تست قبلی کارگر متوقف شده؛ حذف امن است)
        for suffix in ("", ".lock"):
            stale = os.path.join(TMP_DATA, "watch_queue.db" + suffix)
            try:
                if os.path.exists(stale):
                    os.remove(stale)
            except OSError:
                pass
        self.reports = tempfile.mkdtemp(prefix="ict_tk_reports_")
        self.captured = []
        self._saved_process = printer_app.app_core.process_report

        def fake_process(*args, **kwargs):
            self.captured.append(kwargs)
            return "printed", {"filename": os.path.basename(str(args[0])),
                               "status": "PASS"}

        printer_app.app_core.process_report = fake_process
        self.app = printer_app.PrinterApp(self.root, username="admin", role="admin")
        self.app.var_folder.set(self.reports)
        self.app.var_printer.set("POSTEK")
        # دیتابیس بین تست‌های همین فایل مشترک است ← حالت شروع هر تست یکسان می‌شود
        watch_bridge.set_watch_method(self.app.history, "queue")
        watch_bridge.set_watch_recovery(self.app.history, "auto")

    def tearDown(self):
        try:
            self.app.stop_watch()
        finally:
            printer_app.app_core.process_report = self._saved_process
            shutil.rmtree(self.reports, ignore_errors=True)
            config.DB_PATH, config.APP_DATA_DIR, config.LOGIN_REQUIRED = self._saved_config
            for name, module in self._tk_before.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module

    # ------------------------------------------------------------ ابزار
    def _start(self):
        return self.app.start_watch(mark_existing=True)

    def _report(self, name="r1.txt", data=b"PASS\n"):
        path = os.path.join(self.reports, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    @property
    def queue_path(self):
        return os.path.join(TMP_DATA, "watch_queue.db")

    def _counts(self):
        if not os.path.isfile(self.queue_path):
            return None
        return watch_job_queue.WatchJobQueue(self.queue_path).counts()


class TestQueueMethodIsDefault(TkQueueBase):
    def test_default_method_is_queue_without_extra_status_banner(self):
        """روش صف درونی فعال است، اما توضیح روش در نوار وضعیت نمایش داده نمی‌شود."""
        import storage
        fresh = storage.PrintHistory(os.path.join(TMP_DATA, "fresh_default.db"))
        self.assertEqual(watch_bridge.watch_method(fresh), "queue")
        self._start()
        self.assertTrue(self.app.watching)
        self.assertIsNotNone(self.app._queue, "با روش جدید صف باید ساخته شود")
        self.assertIsNotNone(self.app._queue_worker)
        self.assertIn("در حال پایش", self.app.var_status.get())
        self.assertNotIn("روش جدید:", self.app.var_status.get())
        self.assertNotIn("صف پایدار", self.app.var_status.get())

    def test_new_file_is_enqueued_and_processed_by_worker(self):
        """رویداد ← فقط ثبت سریع؛ پردازش/چاپ در کارگرِ جدا انجام می‌شود."""
        self._start()
        # کارگر را موقتاً متوقف می‌کنیم تا «جدا بودنِ پردازش از پایش» قطعی اثبات شود
        # (وگرنه مسابقهٔ ترد بودن و نتیجه قطعی نیست)
        self.assertTrue(self.app._queue_worker.stop())
        path = self._report()
        self.app._on_new_file(path)
        counts = self._counts()
        self.assertEqual(counts["pending"], 1, "رویداد باید فقط سریع در صف ثبت شود")
        self.assertEqual(self.captured, [], "پردازش نباید در تردِ پایش انجام شود")
        # کارگر تازه ← همان پردازشِ قبلی (process_report) دقیقاً یک‌بار اجرا می‌شود
        self.app._start_queue()
        self.assertTrue(
            _wait_until(lambda: (self._counts() or {}).get("done", 0) == 1),
            f"کارگر صف کار را تمام نکرد: {self._counts()}")
        self.assertEqual(len(self.captured), 1)

    def test_duplicate_event_does_not_create_a_second_job(self):
        """تکرار رویداد با امضای یکسان ← کار دوم ساخته نمی‌شود (ضد چاپ تکراری)."""
        self._start()
        path = self._report("same.txt")
        self.app._on_new_file(path)
        self.app._on_new_file(path)
        self.assertTrue(_wait_until(lambda: (self._counts() or {}).get("done", 0) == 1))
        time.sleep(0.2)                       # فرصتِ ساختِ کارِ دومِ ناخواسته
        counts = self._counts()
        self.assertEqual(counts["done"], 1)
        self.assertEqual(counts["pending"], 0)
        self.assertEqual(counts["running"], 0)
        self.assertEqual(len(self.captured), 1)


class TestInlineFallbackKept(TkQueueBase):
    def test_inline_method_processes_immediately_like_before(self):
        """روش فعلی (بازگشت اضطراری) عیناً همان پردازش مستقیم قبلی است."""
        watch_bridge.set_watch_method(self.app.history, "inline")
        self._start()
        self.assertIsNone(self.app._queue, "در روش فعلی نباید صفی در کار باشد")
        path = self._report("now.txt")
        self.app._on_new_file(path)
        self.assertEqual(len(self.captured), 1)     # همان لحظه، بدون صف

    def test_queue_failure_falls_back_to_inline_so_report_is_not_lost(self):
        """اگر صف شروع نشود، رویداد پردازش مستقیم می‌شود — گزارش گم نمی‌شود."""
        self._start()
        self.assertIsNotNone(self.app._queue)
        self.app._queue = None                      # خطای فرضی صف
        path = self._report("fallback.txt")
        self.app._on_new_file(path)
        self.assertEqual(len(self.captured), 1)


class TestStopAndRecovery(TkQueueBase):
    def test_stop_watch_stops_worker_and_keeps_pending_jobs(self):
        """توقف تمیز: کارگر می‌ایستد؛ کارهای pending برای اجرای بعدی می‌مانند."""
        self._start()
        worker = self.app._queue_worker
        self.assertIsNotNone(worker)
        self.app.stop_watch()
        self.assertIsNone(self.app._queue_worker)
        self.assertIsNone(self.app._queue)
        self.assertFalse(worker._ownership.held, "قفل مالکیت باید آزاد شده باشد")
        # کارِ ثبت‌شده بدون کارگر دست‌نخورده می‌ماند (نه پاک می‌شود، نه اجرا)
        watch_job_queue.WatchJobQueue(self.queue_path).enqueue(
            self.reports, os.path.join(self.reports, "pending.txt"), "1:2")
        counts = self._counts()
        self.assertEqual(counts["pending"], 1)

    def test_recovery_policy_from_settings_is_passed_to_worker(self):
        """سیاست بازیابی (خودکار/دستی) از تنظیمات به کارگر Tk هم می‌رسد."""
        watch_bridge.set_watch_recovery(self.app.history, "manual")
        self._start()
        self.assertEqual(self.app._queue_worker._policy, "manual")
        watch_bridge.set_watch_recovery(self.app.history, "auto")
        self._start()
        self.assertEqual(self.app._queue_worker._policy, "auto")

    def test_worker_result_is_dispatched_to_the_ui_thread(self):
        """نتیجهٔ کارگر باید از طریق root.after به ترد اصلی برسد (مثل قبل)."""
        self._start()
        shown = []

        def fake_after(_ms, func, *args):
            shown.append(args)
            return None

        # ویجت جعلی `after` را از `__getattr__` می‌خواند؛ باید در خودِ شیء ثبت شود
        object.__setattr__(self.root, "after", fake_after)
        try:
            path = self._report("ui.txt")
            self.app._on_new_file(path)
            self.assertTrue(_wait_until(lambda: (self._counts() or {}).get("done", 0) == 1))
        finally:
            self.root.__dict__.pop("after", None)
        self.assertEqual(len(shown), 1)
        self.assertEqual(shown[0][0], "printed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
