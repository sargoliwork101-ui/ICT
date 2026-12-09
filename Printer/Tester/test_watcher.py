# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

from watcher import FolderWatcher, EventFolderWatcher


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


if __name__ == "__main__":
    unittest.main()
