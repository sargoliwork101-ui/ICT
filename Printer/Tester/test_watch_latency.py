# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های تأخیرِ پایش — «فایل که بسته شد، همان لحظه چاپ» ۱.۶۶.۱۴۳
# Version: 1.66.144
# -------------------------------------------------------------------
"""درخواست صاحب پروژه: «تأخیر را زیاد نکن، برنامه خیلی طول می‌کشد تا پرینت بگیرد؛
یک روش به‌روز و بهینه برای پایش پوشه پیدا کن».

روش استانداردِ نرم‌افزارهای هات‌فولدر (BarTender / NiceLabel / Loftware):

  رویداد ویندوز (``ReadDirectoryChangesW``) → **«فایل بسته شد؟»** با بازکردن
  انحصاری (``CreateFileW`` با ``dwShareMode=0``) → همان لحظه پردازش/چاپ.

یعنی به‌جای «چند پایشِ متوالی سایز ثابت بماند» (چند ثانیه تأخیر)، بسته‌شدنِ
دستگیرهٔ نویسنده سنجیده می‌شود (چند ده میلی‌ثانیه). قانون قبلی فقط پشتیبان است.
"""
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
CODE_DIR = str(HERE.parent / 'Code')
sys.path.insert(0, str(HERE))
sys.path.insert(0, CODE_DIR)
from test_settings_bridge import SettingsBase  # noqa: E402

import config  # noqa: E402
import main_bridge  # noqa: E402
import watch_bridge  # noqa: E402
import watcher  # noqa: E402

UI = HERE.parent / 'ui'


class FileClosedProbeTest(unittest.TestCase):
    """`file_is_closed`: فقط در ویندوز نظر می‌دهد، بیرون از آن «نمی‌دانم»."""

    def test_outside_windows_returns_unknown(self):
        with mock.patch.object(watcher.os, 'name', 'posix'):
            self.assertIsNone(watcher.file_is_closed('/tmp/x.txt'))

    def test_sharing_violation_means_still_writing(self):
        """خطای ۳۲ ویندوز (sharing violation) = نویسنده هنوز باز است."""
        fake = mock.Mock()
        fake.CreateFileW.return_value = 0xFFFFFFFFFFFFFFFF
        fake.CloseHandle = mock.Mock()
        with mock.patch.object(watcher.os, 'name', 'nt'), \
                mock.patch.object(watcher.ctypes, 'WinDLL', return_value=fake, create=True), \
                mock.patch.object(watcher.ctypes, 'get_last_error', return_value=32, create=True):
            self.assertIs(watcher.file_is_closed('C:/x.txt'), False)

    def test_open_success_means_closed(self):
        fake = mock.Mock()
        fake.CreateFileW.return_value = 1234
        with mock.patch.object(watcher.os, 'name', 'nt'), \
                mock.patch.object(watcher.ctypes, 'WinDLL', return_value=fake, create=True):
            self.assertIs(watcher.file_is_closed('C:/x.txt'), True)
        fake.CloseHandle.assert_called_once()

    def test_unexpected_error_falls_back(self):
        fake = mock.Mock()
        fake.CreateFileW.return_value = 0xFFFFFFFFFFFFFFFF
        with mock.patch.object(watcher.os, 'name', 'nt'), \
                mock.patch.object(watcher.ctypes, 'WinDLL', return_value=fake, create=True), \
                mock.patch.object(watcher.ctypes, 'get_last_error', return_value=5, create=True):
            self.assertIsNone(watcher.file_is_closed('C:/x.txt'))


class InstantReadyTest(unittest.TestCase):
    """فایلِ بسته‌شده در همان **اولین** پایش آماده اعلام می‌شود."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name
        self.path = os.path.join(self.folder, 'report.txt')
        with open(self.path, 'w', encoding='utf-8') as handle:
            handle.write('PASS report')
        self.watcher = watcher.FolderWatcher(self.folder, interval=0.05, stable_polls=1)

    def tearDown(self):
        self.watcher.stop()
        self.tmp.cleanup()

    def test_single_poll_is_enough_when_file_is_closed(self):
        with mock.patch.object(watcher, 'file_is_closed', return_value=True):
            started = time.monotonic()
            ready = self.watcher.poll_once()
            took = time.monotonic() - started
        self.assertIn(self.path, ready, 'با فایلِ بسته، اولین پایش باید آماده بدهد')
        self.assertLess(took, 0.1, 'تشخیص نباید منتظر چند دوره بماند')

    def test_still_open_file_waits_for_stability(self):
        """اگر برنامهٔ دیگری فایل را باز نگه دارد، قانونِ سایزِ ثابت پشتیبان است."""
        with mock.patch.object(watcher, 'file_is_closed', return_value=False):
            self.assertEqual(self.watcher.poll_once(), [], 'فایلِ باز نباید آماده اعلام شود')
            self.assertIn(self.path, self.watcher.poll_once(),
                          'با قانون پشتیبان، بررسیِ دوم آماده می‌کند (نه چند ثانیه بعد)')

    def test_empty_file_is_not_ready_even_if_closed(self):
        empty = os.path.join(self.folder, 'empty.txt')
        with open(empty, 'w', encoding='utf-8'):
            pass
        with mock.patch.object(watcher, 'file_is_closed', return_value=True):
            ready = self.watcher.poll_once()
        self.assertNotIn(empty, ready, 'فایل خالی هنوز نوشته نشده')
        self.assertIn(self.path, ready)


class LatencyBudgetTest(unittest.TestCase):
    """بودجهٔ تأخیر: تنظیمات نباید چند ثانیه انتظار تحمیل کنند."""

    def test_poll_layer_is_fast(self):
        self.assertLessEqual(config.WATCH_INTERVAL_SEC, 0.5)
        self.assertEqual(config.STABLE_POLLS_BEFORE_READY, 1)

    def test_settle_interval_is_short(self):
        folder = tempfile.TemporaryDirectory()
        try:
            event_watcher = watcher.EventFolderWatcher(folder.name)
            self.assertLessEqual(event_watcher.settle_interval, 0.2)
            # ۱۲ × ۰٫۱۵ = ۱٫۸ ثانیه بدترین حالتِ پشتیبان (نه ۴–۵ ثانیه)
            self.assertLessEqual(event_watcher.settle_cycles * event_watcher.settle_interval, 2.0)
        finally:
            folder.cleanup()

    def test_ui_polling_has_no_extra_delay(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertIn('return 2000;', js)
        self.assertNotIn('8000 : 5000', js)
        self.assertNotIn('LITE_ACTIVE ? 4000 : 2000', js)


class LatencyReportTest(SettingsBase):
    """تأخیر واقعی به رابط گزارش می‌شود تا «سریع بودن» قابل دیدن باشد."""

    def _bridge(self):
        return watch_bridge.WatchBridge(
            main_bridge.MainBridge(self.history, username='admin', role='admin',
                                   code='00', permissions=['print']),
            mock.Mock(name='store'))

    def test_latency_is_measured_on_event(self):
        path = os.path.join(self.tmp.name, 'late.txt')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('PASS')
        old = time.time() - 0.3
        os.utime(path, (old, old))
        bridge = self._bridge()
        bridge._push('printed', {'filename': 'late.txt', 'status': 'PASS'}, path)
        payload = bridge.status()
        self.assertGreaterEqual(payload['latency_ms'], 250)
        self.assertLess(payload['latency_ms'], 2000)

    def test_latency_zero_before_any_event(self):
        self.assertEqual(self._bridge().status()['latency_ms'], 0.0)

    def test_ui_shows_latency(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        js = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertIn('id="watch-latency"', html)
        self.assertIn('تأخیر آخرین رویداد', js)


if __name__ == '__main__':
    unittest.main()
