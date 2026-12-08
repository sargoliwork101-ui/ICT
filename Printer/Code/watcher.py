# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پایش پوشهٔ گزارش‌ها (polling ساده و پایدار با stdlib)
# Version: 1.23.5
# -------------------------------------------------------------------

import os
import threading
import time


class FolderWatcher:
    """پوشه را پایش می‌کند و هر فایل .txt که سایزش ثابت شد (نوشتن کامل شد) را به‌عنوان «آماده» برمی‌گرداند."""

    def __init__(self, folder, interval=1.5, stable_polls=2, on_ready=None):
        self.folder = folder
        self.interval = interval
        self.stable_polls = max(1, int(stable_polls))
        self.on_ready = on_ready           # callback(path)
        self._state = {}                   # name -> [size, stable_count, path]
        self._emitted = set()              # فایل‌های قبلاً گزارش‌شده: (name, size, mtime)
        self._stop = threading.Event()
        self._thread = None

    @staticmethod
    def _txt_files(folder):
        try:
            with os.scandir(folder) as it:
                return {e.name: e for e in it
                        if e.is_file() and e.name.lower().endswith(".txt")}
        except OSError:
            return {}

    def poll_once(self):
        """یک دور پایش؛ لیست مسیرهای آماده (جدید و پایدار) را برمی‌گرداند."""
        try:
            entries = self._txt_files(self.folder)
        except OSError:
            return []
        ready = []
        seen = set()
        for name, entry in entries.items():
            seen.add(name)
            try:
                st = entry.stat()
                size = st.st_size
                mtime = st.st_mtime
            except OSError:
                continue
            if (name, size, mtime) in self._emitted:
                # این فایل قبلاً «آماده» اعلام شده؛ تا وقتی وجود دارد و سایزش
                # عوض نشده دوباره گزارش نمی‌شود.
                continue
            prev = self._state.get(name)
            if prev is None:
                self._state[name] = [size, 1, entry.path]
                continue
            prev_size, count, path = prev
            if size != prev_size:
                self._state[name] = [size, 1, entry.path]
                continue
            count += 1
            self._state[name] = [size, count, path]
            if count >= self.stable_polls + 1:   # ۱ پایش اول + N پایش پایداری
                ready.append(entry.path)
                self._emitted.add((name, size, mtime))
                del self._state[name]
        for name in list(self._state):
            if name not in seen:
                del self._state[name]
        return ready

    def mark_existing(self):
        """همهٔ فایل‌های .txt موجود در پوشه را «دیده‌شده» علامت می‌زند تا در پایش
        به‌عنوان فایل جدید چاپ نشوند. فایل‌های قدیمی فقط با دکمهٔ برنامه چاپ می‌شوند."""
        for name, entry in self._txt_files(self.folder).items():
            try:
                st = entry.stat()
            except OSError:
                continue
            self._emitted.add((name, st.st_size, st.st_mtime))

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.is_set():
            ready = self.poll_once()
            if ready and self.on_ready:
                for path in ready:
                    try:
                        self.on_ready(path)
                    except Exception:
                        pass
            time.sleep(self.interval)
