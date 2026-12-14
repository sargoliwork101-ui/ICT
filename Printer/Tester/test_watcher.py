# -*- coding: utf-8 -*-
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

from watcher import (FolderWatcher, EventFolderWatcher, _ChangeOverflow,
                     _ChangeStream, _parse_change_records)


class TestFolderWatcher(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict_watch_")
        self.watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def _write(self, name, data=b"x"):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_new_file_becomes_ready_after_stable_polls(self):
        path = self._write("a.txt", b"hello")
        self.assertEqual(self.watcher.poll_once(), [])      # پایش ۱: شناسایی فایل جدید
        self.assertEqual(self.watcher.poll_once(), [])      # پایش ۲: پایداری ۱
        ready = self.watcher.poll_once()                     # پایش ۳: پایداری ۲ → آماده
        self.assertEqual(ready, [path])
        # بعد از آماده‌شدن، دوباره گزارش نمی‌شود
        self.assertEqual(self.watcher.poll_once(), [])

    def test_growing_file_not_ready_until_stable(self):
        path = self._write("b.txt", b"partial")
        self.watcher.poll_once()                       # پایش ۱: شناسایی
        with open(path, "ab") as fh:
            fh.write(b"-more-data")                    # فایل هنوز در حال نوشتن است
        self.assertEqual(self.watcher.poll_once(), [])  # تغییر سایز ← شمارنده از نو
        self.assertEqual(self.watcher.poll_once(), [])  # پایداری ۱
        self.assertEqual(self.watcher.poll_once(), [path])  # پایداری ۲ → آماده

    def test_ready_file_never_re_emitted(self):
        path = self._write("d.txt", b"stable-content")
        self.watcher.poll_once()
        self.watcher.poll_once()
        ready = self.watcher.poll_once()
        self.assertEqual(ready, [path])
        # پایش‌های بعدی نباید دوباره آن را برگردانند
        for _ in range(5):
            self.assertEqual(self.watcher.poll_once(), [])

    def test_modified_file_reported_again(self):
        path = self._write("e.txt", b"v1")
        self.watcher.poll_once()
        self.watcher.poll_once()
        self.assertEqual(self.watcher.poll_once(), [path])
        with open(path, "wb") as fh:  # محتوای متفاوت با سایز متفاوت
            fh.write(b"v2-longer-content")
        self.watcher.poll_once()
        self.watcher.poll_once()
        self.assertEqual(self.watcher.poll_once(), [path])

    def test_mark_existing_skips_old_files(self):
        old_path = self._write("old.txt", b"legacy")
        self.watcher.mark_existing()
        for _ in range(4):
            self.assertEqual(self.watcher.poll_once(), [])
        # فایل جدید بعد از mark_existing شناسایی و چاپ می‌شود
        new_path = self._write("new.txt", b"fresh")
        self.watcher.poll_once()
        self.watcher.poll_once()
        self.assertEqual(self.watcher.poll_once(), [new_path])

    def test_only_txt_files_are_watched(self):
        self._write("ignore.csv", b"x")
        self.watcher.poll_once()
        self.watcher.poll_once()
        self.watcher.poll_once()
        self.assertEqual(self.watcher.poll_once(), [])

    def test_deleted_file_forgotten(self):
        path = self._write("c.txt", b"abc")
        self.watcher.poll_once()
        os.unlink(path)
        self.assertEqual(self.watcher.poll_once(), [])
        self.assertEqual(self.watcher._state, {})


class TestRecursiveWatch(unittest.TestCase):
    """۱.۴۶.۰ — «هر جایی این فایل آمد برو بررسی کن و پرینت مربوطش را بگیر».

    تیک «زیرپوشه‌ها» باید:
      * فایل داخل زیرپوشه (هر عمقی) را پیدا و «آماده» اعلام کند؛
      * در حالت خاموش، فایل زیرپوشه را **نبیند** (رفتار قبلی دست‌نخورده)؛
      * دو فایل هم‌نام در دو زیرپوشه را دو فایل جدا بداند (باگ کلاسیک تکرارِ نام).
    """

    def setUp(self):
        import shutil                                      # noqa: F401  (پاک‌سازی)
        self.folder = tempfile.mkdtemp(prefix="ict_rec_watch_")
        self.deep = os.path.join(self.folder, "line2", "shiftA")
        os.makedirs(self.deep)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def _write(self, path, data=b"x"):
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def _ready(self, watcher):
        """سه پایش: شناسایی + دو پایداری (stable_polls=2)."""
        watcher.poll_once()
        watcher.poll_once()
        return watcher.poll_once()

    def test_recursive_finds_files_in_subfolders(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        path = self._write(os.path.join(self.deep, "deep.txt"), b"deep")
        self.assertEqual(self._ready(watcher), [path])

    def test_non_recursive_ignores_subfolders(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2)
        self._write(os.path.join(self.deep, "deep.txt"), b"deep")
        self.assertEqual(self._ready(watcher), [])
        # ولی فایل خودِ پوشهٔ اصلی دیده می‌شود
        top = self._write(os.path.join(self.folder, "top.txt"), b"top")
        self.assertEqual(self._ready(watcher), [top])

    def test_same_name_in_two_subfolders_is_two_files(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        other = os.path.join(self.folder, "line5")
        os.makedirs(other)
        first = self._write(os.path.join(self.deep, "report.txt"), b"one")
        second = self._write(os.path.join(other, "report.txt"), b"two")
        ready = self._ready(watcher)
        self.assertEqual(sorted(ready), sorted([first, second]))

    def test_mark_existing_covers_subfolders(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        self._write(os.path.join(self.deep, "old.txt"), b"old")
        watcher.mark_existing()
        for _ in range(4):
            self.assertEqual(watcher.poll_once(), [])
        fresh = self._write(os.path.join(self.deep, "fresh.txt"), b"fresh")
        self.assertEqual(self._ready(watcher), [fresh])

    def test_hidden_and_system_folders_are_skipped(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        for name in (".git", "$RECYCLE.BIN", "__pycache__"):
            folder = os.path.join(self.folder, name)
            os.makedirs(folder, exist_ok=True)
            self._write(os.path.join(folder, "hidden.txt"), b"x")
        self.assertEqual(self._ready(watcher), [])

    def test_only_txt_counts_inside_subfolders(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        self._write(os.path.join(self.deep, "notes.csv"), b"x")
        self.assertEqual(self._ready(watcher), [])

    def test_event_watcher_passes_the_flag_to_the_inner_scanner(self):
        fired = []
        watcher = EventFolderWatcher(self.folder, on_ready=fired.append,
                                     poll_interval=0.05, stable_polls=1, recursive=True)
        self.assertTrue(watcher.recursive)
        self.assertTrue(watcher._inner.recursive)
        path = self._write(os.path.join(self.deep, "deep.txt"), b"deep")
        watcher.poll_once()
        self.assertEqual(watcher.poll_once(), [path])

    def test_event_watcher_is_not_recursive_by_default(self):
        watcher = EventFolderWatcher(self.folder, on_ready=None, poll_interval=0.05)
        self.assertFalse(watcher.recursive)
        self.assertFalse(watcher._inner.recursive)


class TestEventFolderWatcher(unittest.TestCase):
    """پایش رویدادمحور: API و منطق — بدون نیاز به اجرای واقعی ترد/کرنل."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict_event_watch_")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_off_windows_events_flag_disabled(self):
        if os.name == "nt":
            self.skipTest("روی ویندوز رویدادها فعال‌اند")
        self.assertFalse(EventFolderWatcher._events_available())

    def test_poll_once_delegates_and_mark_existing(self):
        fired = []
        w = EventFolderWatcher(self.folder, on_ready=fired.append,
                               poll_interval=0.05, stable_polls=1)
        old_path = os.path.join(self.folder, "old.txt")
        with open(old_path, "wb") as fh:
            fh.write(b"legacy")
        w.mark_existing()                      # فایل‌های قدیمی نباید چاپ شوند
        for _ in range(4):
            self.assertEqual(w.poll_once(), [])
        self.assertEqual(fired, [])
        new_path = os.path.join(self.folder, "new.txt")
        with open(new_path, "wb") as fh:
            fh.write(b"fresh")
        w.poll_once()                          # شناسایی
        self.assertEqual(w.poll_once(), [new_path])   # (stable_polls=1) آماده

    def test_start_and_stop_without_events(self):
        w = EventFolderWatcher(self.folder, on_ready=None, poll_interval=0.05)
        w.start()
        w.stop()
        self.assertTrue(w._stop.is_set())


class TestEventWatcherFinalPoll(unittest.TestCase):
    def test_last_stability_poll_dispatches_newly_ready_file(self):
        from unittest import mock
        import ctypes
        fired = []
        watcher = EventFolderWatcher('C:/reports', on_ready=fired.append,
                                     settle_interval=0, settle_cycles=1)
        watcher._inner = mock.Mock()
        watcher._inner.poll_once.side_effect = [[], ['C:/reports/late.txt']]
        kernel = mock.Mock()
        kernel.FindFirstChangeNotificationW.return_value = 123
        kernel.FindNextChangeNotification.return_value = 1
        watcher._inner._state = {"pending": True}
        def stop_on_second_wait(*_args):
            watcher._stop.set()
            return 258
        kernel.WaitForSingleObject.side_effect = lambda *_args: (watcher.WAIT_OBJECT_0 if kernel.WaitForSingleObject.call_count == 1 else stop_on_second_wait())
        with mock.patch.object(ctypes, 'windll', mock.Mock(kernel32=kernel), create=True):
            watcher._loop_events()
        self.assertEqual(fired, ['C:/reports/late.txt'])
        kernel.FindCloseChangeNotification.assert_called_once_with(123)


class TestEventLoopResponsiveness(unittest.TestCase):
    def test_rearms_before_processing_and_stops_scanning_when_idle(self):
        from unittest.mock import patch
        import ctypes

        calls = []
        w = EventFolderWatcher('folder', settle_interval=0, settle_cycles=12)
        class Kernel:
            def FindFirstChangeNotificationW(self, *args):
                return 123
            def WaitForSingleObject(self, *args):
                if calls.count('wait'):
                    w.stop()
                    return 258
                calls.append('wait')
                return 0
            def FindNextChangeNotification(self, handle):
                calls.append('rearm')
                return 1
            def FindCloseChangeNotification(self, handle):
                calls.append('close')
        def poll():
            calls.append('scan')
            return []
        w._inner.poll_once = poll
        with patch.object(ctypes, 'windll', type('DLL', (), {'kernel32': Kernel()})(), create=True):
            w._loop_events()
        self.assertLess(calls.index('rearm'), calls.index('scan'))
        self.assertLess(calls.count('scan'), 12)


# -------------------------------------------------------------------
# ۱.۶۶.۵۰ — پایش رویدادمحورِ هدفمند: فقط فایلِ تغییریافته بررسی می‌شود
# -------------------------------------------------------------------
class TestTargetedCheckPaths(unittest.TestCase):
    """بررسی هدفمند `FolderWatcher.check_paths` — بدون اسکن کل پوشه."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict_targeted_")
        self.watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def _write(self, name, data=b"x"):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_check_paths_needs_stable_size_before_ready(self):
        path = self._write("a.txt", b"hello")
        self.assertEqual(self.watcher.check_paths([path]), [])      # شناسایی
        self.assertEqual(self.watcher.check_paths([path]), [])      # پایداری ۱
        self.assertEqual(self.watcher.check_paths([path]), [path])  # پایداری ۲ → آماده
        self.assertEqual(self.watcher.check_paths([path]), [])      # دوباره گزارش نمی‌شود

    def test_half_written_file_is_never_ready(self):
        """فایل نیمه‌نوشته تا وقتی سایزش ثابت نشود آماده نمی‌شود (قانون گزارش‌ها)."""
        path = self._write("g.txt", b"partial")
        self.watcher.check_paths([path])
        with open(path, "ab") as fh:                 # هنوز در حال نوشتن
            fh.write(b"-more-data")
        self.assertEqual(self.watcher.check_paths([path]), [])      # سایز عوض ← از نو
        self.assertEqual(self.watcher.check_paths([path]), [])
        self.assertEqual(self.watcher.check_paths([path]), [path])  # بعد از ثابت‌شدن آماده

    def test_only_paths_in_the_list_are_considered(self):
        """فایلِ فهرست‌نشده با بررسی هدفمند مصرف نمی‌شود — بعداً با پایش کامل دیده می‌شود."""
        quiet = self._write("quiet.txt", b"quiet")
        target = self._write("target.txt", b"target")
        self.assertEqual(self.watcher.check_paths([target]), [])
        self.assertEqual(self.watcher.check_paths([target]), [])
        self.assertEqual(self.watcher.check_paths([target]), [target])
        # quiet.txt هرگز در state ننشسته؛ پایش کامل بعدی باید خودش آن را بشناسد
        self.assertEqual(self.watcher._state, {})
        self.assertEqual(self.watcher.poll_once(), [])      # شناسایی
        self.assertEqual(self.watcher.poll_once(), [])      # پایداری ۱
        self.assertEqual(self.watcher.poll_once(), [quiet])  # پایداری ۲ → آماده

    def test_out_of_scope_and_non_txt_paths_are_ignored(self):
        outside_dir = tempfile.mkdtemp(prefix="ict_outside_")
        try:
            outside = os.path.join(outside_dir, "out.txt")
            with open(outside, "wb") as fh:
                fh.write(b"x")
            csv_path = os.path.join(self.folder, "x.csv")
            with open(csv_path, "wb") as fh:
                fh.write(b"x")
            self.assertEqual(self.watcher.check_paths([outside, csv_path]), [])
            self.assertEqual(self.watcher._state, {})
        finally:
            import shutil
            shutil.rmtree(outside_dir, ignore_errors=True)

    def test_deleted_path_leaves_the_pending_state(self):
        path = self._write("d.txt", b"abc")
        self.watcher.check_paths([path])
        self.assertIn(path, self.watcher._state)
        os.unlink(path)
        self.assertEqual(self.watcher.check_paths([path]), [])
        self.assertNotIn(path, self.watcher._state)

    def test_recursive_targeted_check_skips_hidden_dirs(self):
        watcher = FolderWatcher(self.folder, interval=0.05, stable_polls=2, recursive=True)
        hidden_dir = os.path.join(self.folder, ".hidden")
        os.makedirs(hidden_dir, exist_ok=True)
        hidden = os.path.join(hidden_dir, "secret.txt")
        with open(hidden, "wb") as fh:
            fh.write(b"x")
        for _ in range(3):
            self.assertEqual(watcher.check_paths([hidden]), [])
        visible = self._write("visible.txt", b"v")
        for _ in range(2):
            self.assertEqual(watcher.check_paths([visible]), [])
        self.assertEqual(watcher.check_paths([visible]), [visible])


class TestParseChangeRecords(unittest.TestCase):
    """بافر ReadDirectoryChangesW → نام فایل‌های تغییریافته (ریاضی خالص)."""

    @staticmethod
    def _record(name, action=3, next_offset=0):
        raw = name.encode("utf-16-le")
        return struct.pack("<III", next_offset, action, len(raw)) + raw

    def test_single_record(self):
        data = self._record("report.txt")
        self.assertEqual(_parse_change_records(data), ["report.txt"])

    def test_multiple_records_follow_next_offsets(self):
        first = self._record("a.txt", action=1, next_offset=len(self._record("a.txt")))
        second = self._record(os.path.join("sub", "b.txt"), action=5)
        self.assertEqual(_parse_change_records(first + second),
                         ["a.txt", os.path.join("sub", "b.txt")])

    def test_persian_name_is_decoded(self):
        self.assertEqual(_parse_change_records(self._record("گزارش.txt")), ["گزارش.txt"])

    def test_empty_buffer_is_no_changes(self):
        self.assertEqual(_parse_change_records(b""), [])


class _FakeStream:
    """جریان جعلی برای حلقهٔ هدفمند: هر تماس یک دسته نام برمی‌گرداند."""

    def __init__(self, watcher, batches):
        self.watcher = watcher
        self.batches = list(batches)
        self.opened = False
        self.closed = False
        self.reads = 0

    def open(self):
        self.opened = True

    def close(self):
        self.closed = True

    def read_batch(self, timeout_ms):
        self.reads += 1
        if self.batches:
            return self.batches.pop(0)
        self.watcher._stop.set()      # دسته‌ها تمام شد ← پایان حلقه (مثل stop)
        return None


class TestTargetedEventLoop(unittest.TestCase):
    """حلقهٔ رویدادمحور هدفمند — با جریان جعلی، بدون نیاز به ویندوز."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict_evt_targeted_")
        self.fired = []

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def _write(self, name, data=b"x"):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_settles_only_changed_file_and_never_full_scans(self):
        path = self._write("new.txt", b"report")
        watcher = EventFolderWatcher(self.folder, on_ready=self.fired.append,
                                     settle_interval=0, settle_cycles=4)
        full_scans = []
        watcher._inner.poll_once = lambda: full_scans.append(1) or []
        stream = _FakeStream(watcher, [["new.txt"]])
        watcher._loop_targeted(stream=stream)
        self.assertEqual(full_scans, [], "با رویداد هدفمند نباید کل پوشه اسکن شود")
        self.assertEqual(self.fired, [path])
        self.assertTrue(stream.opened and stream.closed)

    def test_unstable_file_waits_for_next_batch_without_full_scan(self):
        path = self._write("slow.txt", b"v1")
        watcher = EventFolderWatcher(self.folder, on_ready=self.fired.append,
                                     settle_interval=0, settle_cycles=1)
        full_scans = []
        watcher._inner.poll_once = lambda: full_scans.append(1) or []
        # دستهٔ اول وسطِ نوشتن می‌رسد (تک چرخه پایداری کافی نیست)؛ دستهٔ دوم تکمیلش می‌کند
        with open(path, "ab") as fh:
            fh.write(b"-part2")
        stream = _FakeStream(watcher, [["slow.txt"], ["slow.txt"]])
        watcher._loop_targeted(stream=stream)
        self.assertEqual(full_scans, [])
        self.assertEqual(self.fired, [path], "فایل کامل‌شده نباید گم شود")

    def test_overflow_falls_back_to_full_scan_so_reports_are_not_lost(self):
        watcher = EventFolderWatcher(self.folder, on_ready=self.fired.append,
                                     settle_interval=0, settle_cycles=1)
        full_scans = []
        watcher._inner.poll_once = lambda: full_scans.append(1) or []

        class OverflowOnce(_FakeStream):
            def read_batch(self, timeout_ms):
                if not self.reads:
                    self.reads += 1
                    raise _ChangeOverflow()
                return super().read_batch(timeout_ms)

        stream = OverflowOnce(watcher, [])
        watcher._loop_targeted(stream=stream)
        self.assertEqual(len(full_scans), 1, "سرریز بافر باید به اسکن کامل (روش قبلی) برگردد")
        self.assertTrue(stream.closed)

    def test_loop_falls_back_to_current_event_loop_when_targeted_fails(self):
        """خرابی حلقهٔ هدفمند ← روش فعلی (FindFirst) و بعد polling؛ هرگز مرگ خاموش."""
        watcher = EventFolderWatcher(self.folder, on_ready=None,
                                     settle_interval=0, poll_interval=0)
        watcher._events_ok = True
        watcher._targeted_ok = True
        tried = []

        def boom(*_a, **_k):
            tried.append("targeted")
            raise OSError("targeted broken")

        def current(*_a, **_k):
            tried.append("current")
            watcher._stop.set()

        watcher._loop_targeted = boom
        watcher._loop_events = current
        watcher._loop()
        self.assertEqual(tried, ["targeted", "current"])

    def test_current_event_loop_runs_when_targeted_unavailable(self):
        watcher = EventFolderWatcher(self.folder, on_ready=None,
                                     settle_interval=0, poll_interval=0)
        watcher._events_ok = True
        watcher._targeted_ok = False        # مثلاً ویندوزِ قدیمی یا API غایب
        tried = []

        def current(*_a, **_k):
            tried.append("current")
            watcher._stop.set()

        watcher._loop_events = current
        watcher._loop()
        self.assertEqual(tried, ["current"])

    def test_targeted_capability_is_windows_only(self):
        if os.name == "nt":
            self.skipTest("روی ویندوز رویدادها فعال‌اند")
        self.assertFalse(EventFolderWatcher._targeted_available())

    def test_change_stream_is_inert_until_opened(self):
        stream = _ChangeStream(self.folder, recursive=True)
        self.assertEqual(stream.folder, self.folder)
        self.assertTrue(stream.recursive)
        self.assertIsNone(stream._handle)


if __name__ == "__main__":
    unittest.main()
