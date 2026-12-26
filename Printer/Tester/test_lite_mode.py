# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های «حالت سبک» و کش پرینترها — ۱.۶۶.۱۴۰
# Version: 1.66.140
# -------------------------------------------------------------------
"""درخواست صاحب پروژه: «برنامه روی سیستم‌های ضعیف هنگ می‌کند».

قانون ۲: این تست‌ها قبل از کد نوشته شدند. چهار چیز سنجیده می‌شود:
  ۱. کشِ فهرست پرینترها (شمارش Win32 در هر `state()` تکرار نشود)
  ۲. تنظیم `ui_lite` (auto/on/off) — ذخیره، بازخوانی، مقدار نامعتبر
  ۳. گیت‌های پایش در `app.js` (تب پنهان / نمای دیگر / فاصلهٔ ۴ ثانیه)
  ۴. ساخت تدریجی تاریخچه و کلاس `lite` در CSS
"""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
CODE_DIR = str(HERE.parent / 'Code')
sys.path.insert(0, str(HERE))
sys.path.insert(0, CODE_DIR)
from test_settings_bridge import SettingsBase  # noqa: E402

import desktop_api  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import watch_bridge  # noqa: E402
import watcher  # noqa: E402
import main_bridge  # noqa: E402
import printing  # noqa: E402
import settings_bridge  # noqa: E402
import storage  # noqa: E402

UI = HERE.parent / 'ui'


class PrinterCacheTest(unittest.TestCase):
    """۱.۶۶.۱۴۰: شمارش پرینترها در هر به‌روزرسانی تکرار نشود."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, 'cache.db')
        self.history = storage.PrintHistory(self.db)
        self.listed = 0
        self.calls = []

        def fake_list():
            self.listed += 1
            self.calls.append('list')
            return ['POSTEK C168', 'PDF Printer']

        self.patches = [
            mock.patch.object(printing, 'list_windows_printers', side_effect=fake_list),
            mock.patch.object(printing, 'get_default_printer', return_value='POSTEK C168'),
            mock.patch.object(printing, 'detect_paper_mm', return_value=(40.0, 30.0)),
            mock.patch.object(printing, 'debug_log_path', return_value='/tmp/log.txt'),
        ]
        for patch in self.patches:
            patch.start()
        self.bridge = main_bridge.MainBridge(
            self.history, username='admin', role='admin', code='00',
            permissions=['print', 'printer', 'folder', 'templates', 'settings', 'history'])

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.tmp.cleanup()

    def test_repeated_state_does_not_reenumerate(self):
        for _ in range(4):
            data = self.bridge.state()
            self.assertIn('POSTEK C168', data['printers'])
        self.assertEqual(self.listed, 1, 'فهرست پرینترها باید یک‌بار خوانده شود')

    def test_invalidate_and_force_refresh(self):
        self.bridge.state()
        self.bridge.invalidate_printers()
        self.bridge.state()
        self.assertEqual(self.listed, 2)
        self.bridge.printer_names(force=True)
        self.assertEqual(self.listed, 3)

    def test_cache_expires(self):
        self.bridge.state()
        self.bridge._printer_cache_at -= main_bridge.PRINTER_CACHE_SECONDS + 1
        self.bridge.state()
        self.assertEqual(self.listed, 2)


class AsyncMarkExistingTest(unittest.TestCase):
    """۱.۶۶.۱۴۰: اسکنِ اولیهٔ پوشهٔ بزرگ، ورود را قفل نکند.

    سه چیز سنجیده می‌شود: (۱) `mark_existing_async` فوراً برمی‌گردد،
    (۲) تا پایانِ اسکن هیچ فایلی «آماده» اعلام نمی‌شود،
    (۳) فایل‌های موجود بعد از اسکن باز هم چاپ نمی‌شوند.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name
        self.path = os.path.join(self.folder, 'old.txt')
        with open(self.path, 'w', encoding='utf-8') as handle:
            handle.write('PASS old file')
        self.watcher = watcher.FolderWatcher(self.folder, interval=0.01, stable_polls=1)

    def tearDown(self):
        self.watcher.stop()
        self.tmp.cleanup()

    def test_async_marking_does_not_block_and_suppresses_events(self):
        original = self.watcher.mark_existing
        release = threading.Event()

        def slow_marking(since=None):
            release.wait(5.0)          # مثل پوشهٔ بزرگ: اسکن چند ثانیه طول می‌کشد
            original(since=since)

        with mock.patch.object(self.watcher, 'mark_existing', side_effect=slow_marking):
            started = time.monotonic()
            self.watcher.mark_existing_async()
            self.assertLess(time.monotonic() - started, 0.05, 'نباید همگام اجرا شود')
            self.assertFalse(self.watcher._marked.is_set())
            collected = []
            for _ in range(3):
                collected.extend(self.watcher.poll_once())
                time.sleep(0.02)
            self.assertEqual(collected, [], 'تا پایان اسکن هیچ رویدادی نباید بیاید')
            release.set()
            self.assertTrue(self.watcher._marked.wait(5.0))
        for _ in range(4):
            collected.extend(self.watcher.poll_once())
            time.sleep(0.02)
        self.assertEqual(collected, [], 'فایل موجود نباید «تازه» حساب شود')

    def test_new_file_after_marking_is_reported(self):
        self.watcher.mark_existing()
        self.assertTrue(self.watcher._marked.is_set())
        new_path = os.path.join(self.folder, 'new.txt')
        with open(new_path, 'w', encoding='utf-8') as handle:
            handle.write('PASS new file')
        ready = []
        for _ in range(4):
            ready.extend(self.watcher.poll_once())
            time.sleep(0.02)
        self.assertIn(new_path, ready)

    def test_event_watcher_delegates(self):
        event_watcher = watcher.EventFolderWatcher(self.folder)
        event_watcher.mark_existing_async()
        self.assertFalse(event_watcher._inner._marked.is_set())
        self.assertTrue(event_watcher._inner._marked.wait(5.0))


class PreExistingScanTest(unittest.TestCase):
    """۱.۶۶.۱۴۱: فایلی که *وسطِ* اسکن اولیه می‌رسد، «موجودِ قبلی» نیست و باید چاپ شود."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name
        self.old_path = os.path.join(self.folder, 'old.txt')
        with open(self.old_path, 'w', encoding='utf-8') as handle:
            handle.write('PASS قدیمی')
        self.watcher = watcher.FolderWatcher(self.folder, interval=0.01, stable_polls=1)

    def tearDown(self):
        self.watcher.stop()
        self.tmp.cleanup()

    def test_file_arriving_during_scan_is_not_marked_as_existing(self):
        started = time.time()
        time.sleep(0.02)
        new_path = os.path.join(self.folder, 'during_scan.txt')
        with open(new_path, 'w', encoding='utf-8') as handle:
            handle.write('PASS تازه')
        self.watcher.mark_existing(since=started)
        marked = {key for key, _size, _mtime in self.watcher._emitted}
        self.assertIn(self.old_path, marked, 'فایل موجود باید علامت بخورد')
        self.assertNotIn(new_path, marked, 'فایل تازه‌رسیده نباید علامت بخورد')

    def test_marking_flag_is_visible(self):
        self.assertFalse(self.watcher.marking)
        self.watcher._marked.clear()
        self.assertTrue(self.watcher.marking)
        self.watcher._marked.set()
        self.assertFalse(self.watcher.marking)


class BusyStatusTest(unittest.TestCase):
    """۱.۶۶.۱۴۱: وضعیت «مشغول» برای نوار «لطفاً منتظر بمانید…»."""

    def _bridge(self, watcher_obj, queue):
        bridge = watch_bridge.WatchBridge.__new__(watch_bridge.WatchBridge)
        bridge._watcher = watcher_obj
        bridge._queue_status = lambda: queue
        bridge._preparing = lambda: bool(getattr(watcher_obj, 'marking', False))
        return bridge

    def test_preparing_has_wait_label(self):
        state = mock.Mock(marking=True)
        busy = self._bridge(state, None)._busy(None)
        self.assertTrue(busy['active'])
        self.assertEqual(busy['kind'], 'preparing')
        self.assertIn('لطفاً منتظر بمانید', busy['label'])

    def test_queue_running_and_pending(self):
        idle_watcher = mock.Mock(marking=False)
        bridge = self._bridge(idle_watcher, None)
        self.assertFalse(bridge._busy(None)['active'])
        running = bridge._busy({'running': 1, 'pending': 2})
        self.assertTrue(running['active'])
        self.assertEqual(running['kind'], 'queue')
        self.assertIn('در حال چاپ', running['label'])
        pending = bridge._busy({'running': 0, 'pending': 3})
        self.assertTrue(pending['active'])
        self.assertIn('صف چاپ', pending['label'])
        self.assertEqual(bridge._busy({'running': 0, 'pending': 0})['active'], False)

    def test_events_payload_carries_busy_and_preparing(self):
        source = pathlib.Path(CODE_DIR, 'watch_bridge.py').read_text(encoding='utf-8')
        self.assertIn('"preparing": self._preparing()', source)
        self.assertIn('"busy": self._busy(queue)', source)


class LiteSettingsTest(SettingsBase):
    """تنظیم `ui_lite`: پیش‌فرض auto، ذخیره و بازخوانی سالم."""

    def test_default_is_auto_everywhere(self):
        self.assertEqual(self.bridge.state()['ui_lite'], 'auto')
        values = [item['value'] for item in self.bridge.state()['ui_lite_modes']]
        self.assertEqual(values, ['auto', 'on', 'off'])
        api = desktop_api.DesktopApi(self.db)
        try:
            self.assertEqual(api.app_state()['ui_lite'], 'auto')
        finally:
            api.shutdown()

    def test_save_on_off_and_read_back(self):
        for mode in ('on', 'off', 'auto'):
            result = self.bridge.save(self.payload(ui_lite=mode))
            self.assertTrue(result['ok'], result)
            self.assertEqual(result['ui_lite'], mode)
            self.assertEqual(self.history.get_kv('ui_lite'), mode)
            self.assertEqual(self.bridge.state()['ui_lite'], mode)
        result = self.bridge.save(self.payload(ui_lite='on'))
        self.assertIn('حالت سبک', result['message'])
        api = desktop_api.DesktopApi(self.db)
        try:
            self.assertEqual(api.app_state()['ui_lite'], 'on')
        finally:
            api.shutdown()

    def test_invalid_value_is_rejected_without_partial_save(self):
        for bad in ('yes', 'ONN', '1', 'روشن'):
            result = self.bridge.save(self.payload(ui_lite=bad, paper_w_mm='77'))
            self.assertFalse(result['ok'], bad)
            self.assertIn('حالت سبک', result['message'])
            self.assertEqual(self.history.get_kv('ui_lite', 'unset'), 'unset')
            self.assertEqual(self.history.get_kv('paper_w_mm', 'unset'), 'unset')

    def test_garbage_in_db_falls_back_to_auto(self):
        self.history.set_kv('ui_lite', 'chaos')
        self.assertEqual(settings_bridge.ui_lite(self.history), 'auto')
        self.assertEqual(self.bridge.state()['ui_lite'], 'auto')

    def test_missing_key_keeps_previous_value(self):
        self.assertTrue(self.bridge.save(self.payload(ui_lite='on'))['ok'])
        self.assertTrue(self.bridge.save(self.payload())['ok'])
        self.assertEqual(self.history.get_kv('ui_lite'), 'on')


class LiteUiTest(unittest.TestCase):
    """سمت رابط: کلاس lite، گیت‌های پایش و ساخت تدریجی تاریخچه."""

    def setUp(self):
        self.js = (UI / 'app.js').read_text(encoding='utf-8')
        self.html = (UI / 'index.html').read_text(encoding='utf-8')
        self.css = (UI / 'style.css').read_text(encoding='utf-8')

    def test_setting_is_visible_in_settings_panel(self):
        self.assertIn('id="set-ui-lite"', self.html)
        self.assertIn('حالت سبک', self.html)
        self.assertIn('set-ui-lite', self.js)
        self.assertIn('ui_lite', self.js)

    def test_lite_class_and_detection(self):
        self.assertIn("document.documentElement.classList.toggle('lite'", self.js)
        self.assertIn('hardwareConcurrency', self.js)
        self.assertIn('deviceMemory', self.js)
        self.assertIn('html.lite', self.css)
        self.assertIn('backdrop-filter:none !important', self.css)

    def test_watch_polling_never_stops_and_never_slows(self):
        """۱.۶۶.۱۴۱/۱۴۳: پایش قطع نمی‌شود و تأخیر هم اضافه نمی‌شود (همیشه ۲ ثانیه)."""
        self.assertIn('function watchHiddenOrOtherView()', self.js)
        self.assertNotIn('if (document.hidden) return;', self.js,
                         'پایش نباید در پس‌زمینه کامل قطع شود')
        self.assertIn('function watchIntervalMs()', self.js)
        self.assertIn('return 2000;', self.js)
        self.assertNotIn('8000 : 5000', self.js, 'کندکردنِ پایش ممنوع است')
        self.assertNotIn('LITE_ACTIVE ? 4000 : 2000', self.js, 'حالت سبک نباید پایش را کند کند')
        self.assertIn("addEventListener('visibilitychange'", self.js)
        self.assertIn('skipList', self.js)

    def test_wait_banner_exists_and_is_wired(self):
        """۱.۶۶.۱۴۱: «لطفاً منتظر بمانید…» برای کارِ پشت‌صحنه."""
        self.assertIn('id="busy-note"', self.html)
        self.assertIn('id="busy-text"', self.html)
        self.assertIn('لطفاً منتظر بمانید', self.html)
        self.assertIn('function renderBusy(busy)', self.js)
        self.assertIn('function showWait(label)', self.js)
        self.assertIn('function clearWait()', self.js)
        self.assertIn('renderBusy(data.busy)', self.js)
        self.assertIn("$('btn-login').textContent = 'لطفاً منتظر بمانید…'", self.js)
        self.assertIn('.busy-note', self.css)

    def test_watch_list_is_not_rebuilt_without_new_events(self):
        self.assertIn('eventsChanged', self.js)
        self.assertIn("opts.eventsChanged === false", self.js)

    def test_history_is_built_in_chunks(self):
        self.assertIn('const HIST_CHUNK = 150;', self.js)
        self.assertIn('const buildRow = (row) => {', self.js)
        self.assertIn('نمایش بیشتر', self.js)
        self.assertIn('.hist-more-row', self.css)

    def test_lite_mode_is_applied_on_boot_and_save(self):
        self.assertGreaterEqual(self.js.count('applyLite('), 4)
        self.assertRegex(self.js, r"ui_lite: \$\('set-ui-lite'\)")


class PrinterUiStateTest(unittest.TestCase):
    """`app_state` باید حالت سبک را از همان ورود بدهد."""

    def test_app_state_contains_ui_lite(self):
        source = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertIn('applyLite(state.ui_lite)', source)
        state_source = (HERE.parent / 'Code' / 'desktop_api.py').read_text(encoding='utf-8')
        self.assertIn('settings_bridge.ui_lite(self._history)', state_source)


if __name__ == '__main__':
    unittest.main()
