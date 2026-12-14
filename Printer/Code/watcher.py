# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پایش پوشهٔ گزارش‌ها — رویدادمحور (FindFirstChangeNotificationW) + fallback polling
# Version: 1.48.0
# -------------------------------------------------------------------

import os
import threading
import time


# ۱.۴۶.۰: پوشه‌هایی که هرگز نباید پیمایش شوند (حتی در حالت «زیرپوشه‌ها هم باشند»)
SKIP_DIRS = {"system volume information", "$recycle.bin", "recycler",
             "node_modules", "__pycache__", "windows", "program files"}


import logging

logger = logging.getLogger(__name__)

def _is_txt(name):
    """فقط گزارش‌های .txt — پسوند بی‌حساس به بزرگ/کوچک‌نویسی."""
    return str(name).lower().endswith(".txt")


def _skip_dir(name):
    """پوشهٔ مخفی یا سیستمی؟ (در حالت بازگشتی نادیده گرفته می‌شود)"""
    text = str(name)
    return text.startswith(".") or text.strip().lower() in SKIP_DIRS


class FolderWatcher:
    """پوشه را پایش می‌کند و هر فایل .txt که سایزش ثابت شد (نوشتن کامل شد) را برمی‌گرداند.

    ۱.۴۶.۰ — «زیرپوشه‌ها هم بررسی شوند» (درخواست صاحب پروژه: «هر جایی این فایل آمد
    برو بررسی کن و پرینت مربوطش را بگیر»). با ``recursive=True`` همهٔ زیرپوشه‌ها هم
    پیمایش می‌شوند. شناسهٔ هر فایل **مسیر کامل** است (نه فقط نام فایل)، وگرنه دو فایل
    هم‌نام در دو زیرپوشه یکدیگر را «دیده‌شده» می‌کردند و یکی چاپ نمی‌شد.
    """

    def __init__(self, folder, interval=1.5, stable_polls=2, on_ready=None, recursive=False):
        self.folder = folder
        self.interval = interval
        self.stable_polls = max(1, int(stable_polls))
        self.on_ready = on_ready           # callback(path)
        self.recursive = bool(recursive)
        self._state = {}                   # path -> [size, stable_count, path]
        self._emitted = set()              # فایل‌های قبلاً گزارش‌شده: (path, size, mtime)
        self._stop = threading.Event()
        self._thread = None

    @staticmethod
    def _txt_files(folder):
        """فایل‌های .txt همین پوشه — کلید: مسیر کامل."""
        try:
            with os.scandir(folder) as it:
                return {e.path: e for e in it
                        if e.is_file() and _is_txt(e.name)}
        except OSError:
            return {}

    def _walk_dirs(self, root=None):
        """همهٔ پوشه‌های زیرمجموعه (به‌جز پوشه‌های سیستمی/مخفی) — برای حالت بازگشتی."""
        base = root or self.folder
        for current, dirs, _files in os.walk(base, onerror=lambda _e: None):
            dirs[:] = [d for d in dirs if not _skip_dir(d)]
            yield current

    def _scan(self):
        """همهٔ فایل‌های .txt — در حالت بازگشتی از همهٔ زیرپوشه‌ها هم، کلید: مسیر کامل."""
        if not self.recursive:
            return self._txt_files(self.folder)
        found = {}
        for current in self._walk_dirs():
            found.update(self._txt_files(current))
        return found

    def poll_once(self):
        """یک دور پایش؛ لیست مسیرهای آماده (جدید و پایدار) را برمی‌گرداند."""
        try:
            entries = self._scan()
        except OSError:
            return []
        ready = []
        seen = set()
        for key, entry in entries.items():
            seen.add(key)
            try:
                st = entry.stat()
                size = st.st_size
                mtime = st.st_mtime
            except OSError:
                continue
            if (key, size, mtime) in self._emitted:
                # این فایل قبلاً «آماده» اعلام شده؛ تا وقتی وجود دارد و سایزش
                # عوض نشده دوباره گزارش نمی‌شود.
                continue
            prev = self._state.get(key)
            if prev is None:
                self._state[key] = [size, 1, entry.path]
                continue
            prev_size, count, path = prev
            if size != prev_size:
                self._state[key] = [size, 1, entry.path]
                continue
            count += 1
            self._state[key] = [size, count, path]
            if count >= self.stable_polls + 1:   # ۱ پایش اول + N پایش پایداری
                ready.append(entry.path)
                self._emitted.add((key, size, mtime))
                del self._state[key]
        for key in list(self._state):
            if key not in seen:
                del self._state[key]
        return ready

    def mark_existing(self):
        """همهٔ فایل‌های .txt موجود در پوشه را «دیده‌شده» علامت می‌زند تا در پایش
        به‌عنوان فایل جدید چاپ نشوند. فایل‌های قدیمی فقط با دکمهٔ برنامه چاپ می‌شوند."""
        for key, entry in self._scan().items():
            try:
                st = entry.stat()
            except OSError:
                continue
            self._emitted.add((key, st.st_size, st.st_mtime))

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
                        logger.debug("exception swallowed (A14)", exc_info=True)
                        pass
            time.sleep(self.interval)


class EventFolderWatcher:
    """پایش پوشه با «رویدادهای سیستم‌عامل» — بدون هیچ polling دوره‌ای در حالت بی‌کار.

    روی ویندوز از FindFirstChangeNotificationW استفاده می‌کند: ترد پایش در کرنل ویندوز
    می‌خوابد و فقط وقتی فایلی در پوشه نوشته/تغییر نام می‌دهد بیدار می‌شود —
    مصرف CPU در حالت عادی ≈ صفر (حتی با صدها فایل در پوشه).
    بعد از بیدار شدن، پایداری سایز فایل با polling سبک و کوتاه‌مدت بررسی می‌شود.

    در پلتفرم‌های غیر ویندوز یا هنگام خطای کرنل، خودکار به polling سبک
    (FolderWatcher با ``poll_interval``) برمی‌گردد.
    """

    WAIT_OBJECT_0 = 0

    FILE_NOTIFY_CHANGE_FILE_NAME = 0x00000001
    FILE_NOTIFY_CHANGE_SIZE = 0x00000008
    FILE_NOTIFY_CHANGE_LAST_WRITE = 0x00000010
    FILE_NOTIFY_CHANGE_CREATION = 0x00000040

    def __init__(self, folder, on_ready=None, *, settle_interval=0.15, settle_cycles=12,
                 poll_interval=0.5, stable_polls=2, recursive=False):
        self.folder = folder
        self.on_ready = on_ready
        # ۱.۴۶.۰: «زیرپوشه‌ها هم بررسی شوند» — هم در پیمایش و هم در رویدادهای ویندوز
        self.recursive = bool(recursive)
        self._inner = FolderWatcher(folder, interval=settle_interval,
                                    stable_polls=stable_polls, on_ready=on_ready,
                                    recursive=self.recursive)
        self.settle_interval = settle_interval
        self.settle_cycles = max(1, int(settle_cycles))
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._thread = None
        self._events_ok = self._events_available()

    # -------- دسترس‌پذیری API ویندوز --------
    @staticmethod
    def _events_available():
        if os.name != "nt":
            return False
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            for name in ("FindFirstChangeNotificationW", "FindNextChangeNotification",
                         "FindCloseChangeNotification", "WaitForSingleObject"):
                getattr(k32, name)
            k32.FindFirstChangeNotificationW.restype = ctypes.c_void_p
            return True
        except Exception:
            return False

    # -------- همان رابطهٔ FolderWatcher (سازگار با تست‌ها و کد قدیمی) --------
    def poll_once(self):
        return self._inner.poll_once()

    def mark_existing(self):
        self._inner.mark_existing()

    # -------- کنترل چرخهٔ عمر --------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        if self._events_ok:
            try:
                self._loop_events()
                return
            except Exception:
                # هر خطای غیرمنتظره ← fallback به polling سبک (هرگز بی‌صدا نمی‌میرد)
                pass
        while not self._stop.is_set():
            self._emit(self._inner.poll_once())
            time.sleep(self.poll_interval)

    def _emit(self, ready):
        if ready and self.on_ready:
            for path in ready:
                try:
                    self.on_ready(path)
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    pass

    def _loop_events(self):
        import ctypes
        k32 = ctypes.windll.kernel32
        flags = (self.FILE_NOTIFY_CHANGE_FILE_NAME | self.FILE_NOTIFY_CHANGE_SIZE |
                 self.FILE_NOTIFY_CHANGE_LAST_WRITE | self.FILE_NOTIFY_CHANGE_CREATION)
        # آرگومان دوم = bWatchSubtree: در حالت بازگشتی، تغییر زیرپوشه‌ها هم بیدار می‌کند
        handle = k32.FindFirstChangeNotificationW(self.folder, self.recursive, flags)
        if handle is None or handle == 0xFFFFFFFFFFFFFFFF:
            raise OSError("FindFirstChangeNotificationW failed")
        try:
            while not self._stop.is_set():
                r = k32.WaitForSingleObject(handle, 500)  # برای چک دوره‌ایِ stop
                if r == self.WAIT_OBJECT_0:
                    # Arm first so changes arriving during scans remain signalled.
                    if not k32.FindNextChangeNotification(handle):
                        raise OSError("FindNextChangeNotification failed")
                    for _ in range(self.settle_cycles):
                        if self._stop.is_set():
                            break
                        self._emit(self._inner.poll_once())
                        if not self._inner._state:
                            break
                        if self._stop.wait(self.settle_interval):
                            break
                    else:
                        self._emit(self._inner.poll_once())
                elif r != 258:  # WAIT_TIMEOUT
                    raise OSError(f"WaitForSingleObject failed: {r}")
        finally:
            k32.FindCloseChangeNotification(handle)
