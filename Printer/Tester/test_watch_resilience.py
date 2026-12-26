# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های مقاوم‌سازی پایش — «دو چاپ، بعد هنگ» ۱.۶۶.۱۴۲
# Version: 1.66.142
# -------------------------------------------------------------------
"""درخواست صاحب پروژه: «الان دو تا پرینت می‌گیره بعد برنامه هنگ می‌کنه».

سه علتِ ساختاری که «هنگ بعد از چند چاپ» می‌سازند این‌جا سنجیده می‌شوند:
  ۱. کارِ سنگینِ دیتابیس (آمار/صف) در هر پرسشِ ۲ ثانیه‌ای ← کش کوتاه
  ۲. چاپِ گیرکرده در درایور ← پرچم «در حال چاپ… N ثانیه» به‌جای سکوت
  ۳. مردنِ بی‌صدای حلقهٔ پایش ← خطا ثبت می‌شود و نگهبان خودش ری‌استارت می‌کند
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

import main_bridge  # noqa: E402
import storage  # noqa: E402
import watch_bridge  # noqa: E402
import watcher  # noqa: E402

UI = HERE.parent / 'ui'


class SampleWatcher:
    """پایشگرِ جعلیِ ساده: «زنده/مرده» و شمارشِ start()."""

    def __init__(self, alive=True):
        self.alive_flag = alive
        self.starts = 0
        self.last_error = ''
        self.last_poll_ms = 1.5
        self.marking = False

    @property
    def alive(self):
        return self.alive_flag

    def start(self):
        self.starts += 1
        self.alive_flag = True

    def stop(self):
        self.alive_flag = False

    def mark_existing(self):
        pass

    def mark_existing_async(self):
        pass


def make_bridge(watcher_obj=None, queue=None):
    """پلِ پایشِ سبک برای تست‌های واحد (بدون پوشه/پرینتر واقعی)."""
    bridge = watch_bridge.WatchBridge.__new__(watch_bridge.WatchBridge)
    bridge._watcher = watcher_obj
    bridge._watching = watcher_obj is not None
    bridge._message = 'در حال پایش خودکار پوشه: X'
    bridge._queue_status = lambda: queue
    bridge._preparing = lambda: bool(getattr(watcher_obj, 'marking', False))
    bridge._restarts = 0
    bridge._last_guard_error = ''
    bridge._print_started = None
    bridge._print_job = ''
    bridge._stats_cache = (0.0, None)
    bridge._queue_cache = (0.0, None)
    bridge._stats_ttl = 1.5
    return bridge


class StatsCacheTest(SettingsBase):
    """آمارِ کارت پایش نباید در هر پرسشِ ۲ ثانیه‌ای از نو شمرده شود."""

    def _bridge(self):
        return watch_bridge.WatchBridge(
            main_bridge.MainBridge(self.history, username='admin', role='admin',
                                   code='00', permissions=['print']),
            mock.Mock(name='store'))

    def test_repeated_calls_use_cache(self):
        bridge = self._bridge()
        calls = {'n': 0}
        original = self.history.stats

        def counting(*args, **kwargs):
            calls['n'] += 1
            return original(*args, **kwargs)

        with mock.patch.object(self.history, 'stats', side_effect=counting):
            for _ in range(5):
                self.assertIn('stats', bridge.status())
        self.assertEqual(calls['n'], 1, 'آمار باید یک‌بار شمرده شود، نه پنج بار')
        bridge.invalidate_caches()
        with mock.patch.object(self.history, 'stats', side_effect=counting):
            bridge.status()
        self.assertEqual(calls['n'], 2, 'بعد از باطل‌شدن کش باید دوباره شمرده شود')

    def test_new_event_invalidates_cache(self):
        bridge = self._bridge()
        bridge.status()
        self.assertIsNotNone(bridge._stats_cache[1], 'پس از خواندن، کش باید پر باشد')
        bridge._push('printed', {'filename': 'a.txt', 'status': 'PASS', 'serial': 'S1'})
        self.assertIsNone(bridge._stats_cache[1], 'با رویداد تازه، کش باید باطل شود')
        self.assertIsNone(bridge._queue_cache[1], 'کش صف هم باید باطل شود')

    def test_queue_status_is_cached(self):
        bridge = make_bridge(SampleWatcher())
        calls = {'n': 0}

        def status():
            calls['n'] += 1
            return {'pending': 0, 'running': 0, 'uncertain': 0}

        bridge._queue_status = status
        for _ in range(4):
            bridge._queue_status_cached()
        self.assertEqual(calls['n'], 1)


class PrintingWatchdogTest(unittest.TestCase):
    """چاپِ گیرکرده باید «در حال چاپ… N ثانیه» بدهد، نه سکوت و نه هنگِ ظاهری."""

    def test_short_print_does_not_show_banner(self):
        bridge = make_bridge(SampleWatcher())
        bridge._print_started = time.monotonic()
        self.assertFalse(bridge._busy(None)['active'])

    def test_long_print_shows_seconds(self):
        bridge = make_bridge(SampleWatcher())
        bridge._print_started = time.monotonic() - 12
        bridge._print_job = 'r1.txt'
        busy = bridge._busy(None)
        self.assertTrue(busy['active'])
        self.assertEqual(busy['kind'], 'printing')
        self.assertIn('در حال چاپ', busy['label'])
        self.assertIn('r1.txt', busy['label'])
        self.assertIn('لطفاً منتظر بمانید', busy['label'])

    def test_flag_is_cleared_after_processing(self):
        """حتی با خطای پردازش، پرچمِ چاپ پاک می‌شود (finally)."""
        source = pathlib.Path(CODE_DIR, 'watch_bridge.py').read_text(encoding='utf-8')
        block = source[source.index('self._print_started = time.monotonic()'):]
        block = block[:block.index('return result, parsed or {}')]
        self.assertIn('finally:', block)
        self.assertIn('self._print_started = None', block)


class GuardTest(unittest.TestCase):
    """نگهبانِ پایش: حلقهٔ مرده بدون دخالت کاربر دوباره راه می‌افتد."""

    def test_tick_restarts_dead_watcher(self):
        watcher_obj = SampleWatcher(alive=False)
        bridge = make_bridge(watcher_obj)
        self.assertTrue(bridge._guard_tick())
        self.assertEqual(watcher_obj.starts, 1)
        self.assertEqual(bridge._restarts, 1)
        self.assertIn('دوباره راه‌اندازی شد', bridge._message)
        self.assertFalse(bridge._guard_tick(), 'حلقهٔ زنده نباید دوباره شروع شود')
        self.assertEqual(watcher_obj.starts, 1)

    def test_guard_does_nothing_when_stopped(self):
        watcher_obj = SampleWatcher(alive=False)
        bridge = make_bridge(watcher_obj)
        bridge._watching = False
        self.assertFalse(bridge._guard_tick())
        self.assertEqual(watcher_obj.starts, 0)

    def test_start_failure_is_recorded(self):
        watcher_obj = SampleWatcher(alive=False)
        watcher_obj.start = mock.Mock(side_effect=OSError('دسترسی رد شد'))
        bridge = make_bridge(watcher_obj)
        self.assertFalse(bridge._guard_tick())
        self.assertIn('دسترسی رد شد', bridge._last_guard_error)

    def test_health_reports_state(self):
        bridge = make_bridge(SampleWatcher(alive=False))
        health = bridge.health()
        self.assertFalse(health['alive'])
        self.assertTrue(health['watching'])
        self.assertEqual(health['restarts'], 0)
        self.assertEqual(health['last_poll_ms'], 1.5)
        self.assertFalse(health['printing'])

    def test_payload_contains_health(self):
        source = pathlib.Path(CODE_DIR, 'watch_bridge.py').read_text(encoding='utf-8')
        self.assertIn('"health": self.health()', source)


class WatchLoopSurvivesErrorsTest(unittest.TestCase):
    """یک دورِ خطادار نباید حلقهٔ پایش را بکشد (و خطا باید ثبت شود)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.watcher = watcher.FolderWatcher(self.tmp.name, interval=0.01, stable_polls=1)

    def tearDown(self):
        self.watcher.stop()
        self.tmp.cleanup()

    def test_safe_poll_swallows_and_records(self):
        with mock.patch.object(self.watcher, 'poll_once', side_effect=RuntimeError('فایل قفل است')):
            self.assertEqual(self.watcher.safe_poll(), [])
        self.assertIn('فایل قفل است', self.watcher.last_error)
        self.assertGreaterEqual(self.watcher.poll_count, 1)

    def test_safe_poll_clears_error_on_success(self):
        self.watcher.last_error = 'قبلی'
        self.assertEqual(self.watcher.safe_poll(), [])
        self.assertEqual(self.watcher.last_error, '')

    def test_thread_stays_alive_after_error(self):
        with mock.patch.object(self.watcher, 'poll_once', side_effect=RuntimeError('خراب')):
            self.watcher.start()
            time.sleep(0.15)
            self.assertTrue(self.watcher.alive, 'حلقه نباید بمیرد')
        self.assertIn('خراب', self.watcher.last_error)


class BackgroundUiTest(unittest.TestCase):
    """سمت رابط: پایشِ بدون همپوشانی + نوار انتظارِ پاسخِ کند."""

    def setUp(self):
        self.js = (UI / 'app.js').read_text(encoding='utf-8')

    def test_poll_loop_is_self_scheduling(self):
        self.assertIn('watchLooping', self.js)
        self.assertIn('watchTimer = setTimeout(tick, watchIntervalMs())', self.js)
        self.assertNotIn('setInterval(refreshWatch', self.js,
                         'پرسشِ هم‌زمانِ تکراری نباید باقی بماند')

    def test_slow_response_shows_wait(self):
        self.assertIn('WATCH_SLOW_MS', self.js)
        self.assertIn('پاسخ سرور کند است — لطفاً منتظر بمانید…', self.js)

    def test_busy_note_prefers_server_state(self):
        self.assertIn('function paintBusy()', self.js)
        self.assertIn('const server = BUSY.server && BUSY.server.active ? BUSY.server : null;', self.js)


if __name__ == '__main__':
    unittest.main()
