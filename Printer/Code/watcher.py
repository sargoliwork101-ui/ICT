# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پایش پوشهٔ گزارش‌ها — رویدادمحور هدفمند (فقط فایل تغییریافته)
#         + روش فعلی (FindFirstChangeNotificationW + اسکن کامل) + fallback polling
# Version: 1.48.0
# -------------------------------------------------------------------
"""تشخیص فایل جدید در سه لایهٔ پشت سر هم — هیچ‌وقت بدون پایش نمی‌ماند:

۱. **هدفمند (پیش‌فرض روی ویندوز):** با `ReadDirectoryChangesW` فقط نامِ فایل‌های
   تغییریافته می‌آید و فقط همان‌ها بررسی می‌شوند (نه اسکن پی‌درپی کل پوشه).
   قانون پایداری سایز سر جایش است: فایل نیمه‌نوشته تا ثابت‌نشدن سایز «آماده»
   اعلام نمی‌شود و کلید ضدگزارش‌دوباره `(path, size, mtime)` مانع چاپ تکراری است.
۲. **روش فعلی (بازگشت):** `FindFirstChangeNotificationW` + اسکن کامل پوشه —
   همان رفتار قبلی، وقتی رویداد هدفمند در دسترس نیست یا خطا بدهد.
۳. **polling سبک:** وقتی هیچ رویدادی در دسترس نیست (سیستم‌عامل غیر ویندوز).

سرریز بافر تغییرات ویندوز (`ERROR_NOTIFY_ENUM_DIR`) همیشه به اسکن کامل برمی‌گردد
تا گزارشی گم نشود؛ هیچ خطایی ترد پایش را نمی‌کُشد.
"""

import ctypes
import logging
import os
import struct
import threading
import time

logger = logging.getLogger(__name__)

# ۱.۴۶.۰: پوشه‌هایی که هرگز نباید پیمایش شوند (حتی در حالت «زیرپوشه‌ها هم باشند»)
SKIP_DIRS = {"system volume information", "$recycle.bin", "recycler",
             "node_modules", "__pycache__", "windows", "program files"}


def _is_txt(name):
    """فقط گزارش‌های .txt — پسوند بی‌حساس به بزرگ/کوچک‌نویسی."""
    return str(name).lower().endswith(".txt")


def _skip_dir(name):
    """پوشهٔ مخفی یا سیستمی؟ (در حالت بازگشتی نادیده گرفته می‌شود)"""
    text = str(name)
    return text.startswith(".") or text.strip().lower() in SKIP_DIRS


def _last_error():
    """کد خطای آخرین API ویندوز؛ خارج از ویندوز چون در دسترس نیست صفر می‌دهد."""
    try:
        return ctypes.GetLastError()
    except Exception:
        return 0


def file_is_closed(path):
    """۱.۶۶.۱۴۳: آیا نویسنده فایل را **بسته** است؟ — روش استانداردِ نرم‌افزارهای
    «هات‌فولدر/چاپ خودکار» در ویندوز (BarTender، NiceLabel، Loftware و ابزارهای
    مانیتورِ پوشه هم همین کار را می‌کنند):

    ``CreateFileW`` با اشتراکِ صفر (``dwShareMode=0``) — اگر برنامهٔ نویسنده هنوز
    فایل را باز داشته باشد، ویندوز خطای ۳۲ (sharing violation) می‌دهد؛ اگر باز
    شود، یعنی نوشتن تمام شده و فایل «آماده» است.

    خروجی: ``True`` آماده · ``False`` هنوز در حال نوشتن · ``None`` نمی‌دانم
    (خارج از ویندوز یا خطای دیگر ← همان قانون قبلیِ «سایز ثابت» تصمیم می‌گیرد).
    """
    if os.name != "nt":
        return None
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create = k32.CreateFileW
        create.restype = ctypes.c_void_p
        create.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                           ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                           ctypes.c_void_p]
        handle = create(str(path), 0x80000000, 0, None, 3, 0x80, None)
    except Exception:
        return None
    invalid = (None, ctypes.c_void_p(-1).value, 0xFFFFFFFFFFFFFFFF)
    if handle not in invalid:
        try:
            k32.CloseHandle(ctypes.c_void_p(handle))
        except Exception:
            pass
        return True
    try:
        error = ctypes.get_last_error()
    except Exception:
        return None
    if error == 32:          # ERROR_SHARING_VIOLATION — هنوز باز است
        return False
    if error == 33:          # ERROR_LOCK_VIOLATION
        return False
    return None


def _parse_change_records(data):
    """بافر `ReadDirectoryChangesW` → فهرست نام‌های تغییریافته (نسبی به پوشه).

    هر رکورد: `NextEntryOffset(4) + Action(4) + FileNameLength(4) + UTF-16-LE`.
    کد Action (ساخت/حذف/تغییر/تغییر نام) نادیده گرفته می‌شود — همان فهرست مسیرها
    کافی است؛ تصمیم «آماده شد؟» با قانون پایداری سایز گرفته می‌شود.
    """
    names = []
    offset = 0
    size = len(data)
    while offset + 12 <= size:
        next_offset, _action, name_len = struct.unpack_from("<III", data, offset)
        end = offset + 12 + name_len
        if name_len and end <= size:
            raw = data[offset + 12:end]
            names.append(raw.decode("utf-16-le", errors="replace"))
        if next_offset == 0:
            break
        offset = next_offset
    return names


class _ChangeOverflow(Exception):
    """سرریز بافر تغییرات ویندوز — باید به اسکن کامل برگردیم تا گزارشی گم نشود."""


class _OVERLAPPED(ctypes.Structure):
    """ساختار OVERLAPPED ویندوز (چیدمان ۶۴ بیتی: 8+8+4+4+8)."""

    _fields_ = [("Internal", ctypes.c_void_p),
                ("InternalHigh", ctypes.c_void_p),
                ("Offset", ctypes.c_uint32),
                ("OffsetHigh", ctypes.c_uint32),
                ("hEvent", ctypes.c_void_p)]


class _ChangeStream:
    """جریان رویدادهای پوشه با `ReadDirectoryChangesW` (فقط ویندوز).

    فقط لایهٔ خام ctypes است: `open` ← `read_batch` ← `close`. منطق پایداری و
    تشخیص «آماده» در `FolderWatcher.check_paths` می‌ماند تا هر دو مسیر (کامل و
    هدفمند) از یک قانون استفاده کنند. برای تست‌ها می‌شود جریان جعلی تزریق کرد.
    """

    FILE_LIST_DIRECTORY = 0x0001
    FILE_SHARE_READ = 0x0001
    FILE_SHARE_WRITE = 0x0002
    FILE_SHARE_DELETE = 0x0004
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    FILE_FLAG_OVERLAPPED = 0x40000000
    ERROR_NOTIFY_ENUM_DIR = 0x3FE            # ۱۰۲۲ — سرریز بافر تغییرات
    WAIT_OBJECT_0 = 0
    WAIT_TIMEOUT = 258
    BUFFER_SIZE = 64 * 1024                  # سقف توصیه‌شدهٔ مایکروسافت برای شبکه
    NOTIFY_FILTER = (0x00000001 |            # FILE_NOTIFY_CHANGE_FILE_NAME
                     0x00000008 |            # FILE_NOTIFY_CHANGE_SIZE
                     0x00000010 |            # FILE_NOTIFY_CHANGE_LAST_WRITE
                     0x00000040)             # FILE_NOTIFY_CHANGE_CREATION

    def __init__(self, folder, recursive=False, k32=None):
        self.folder = folder
        self.recursive = bool(recursive)
        self._k32 = k32                      # تزریقی برای تست؛ None ← kernel32 واقعی
        self._handle = None
        self._event = None
        self._buf = None
        self._returned = None
        self._overlapped = None
        self._armed = False

    # ------------------------------------------------------------ ویندوز
    def _kernel(self):
        if self._k32 is None:
            self._k32 = ctypes.windll.kernel32
        return self._k32

    def _configure_signatures(self, k32):
        """امضای APIها را برای ۶۴ بیت تنظیم می‌کند (فقط kernel32 واقعی)."""
        from ctypes import wintypes
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.c_void_p]
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.CreateEventW.restype = ctypes.c_void_p
        k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL,
                                     ctypes.c_void_p]
        k32.ReadDirectoryChangesW.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL,
            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(_OVERLAPPED), ctypes.c_void_p,
        ]
        k32.ReadDirectoryChangesW.restype = wintypes.BOOL
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        k32.WaitForSingleObject.restype = wintypes.DWORD
        k32.GetOverlappedResult.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED),
            ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
        ]
        k32.GetOverlappedResult.restype = wintypes.BOOL
        if hasattr(k32, "CancelIoEx"):
            k32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED)]
            k32.CancelIoEx.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = wintypes.BOOL

    def open(self):
        """هندل پوشه + رویداد + بافر می‌سازد؛ در شکست تمیز بلند می‌شود."""
        k32 = self._kernel()
        try:
            if not hasattr(k32, "_ict_configured"):
                self._configure_signatures(k32)
                try:
                    k32._ict_configured = True
                except AttributeError:
                    pass
        except (AttributeError, TypeError):
            pass  # جریان جعلیِ تست — نیازی به امضای ویندوز ندارد
        handle = k32.CreateFileW(
            self.folder, self.FILE_LIST_DIRECTORY,
            self.FILE_SHARE_READ | self.FILE_SHARE_WRITE | self.FILE_SHARE_DELETE,
            None, self.OPEN_EXISTING,
            self.FILE_FLAG_BACKUP_SEMANTICS | self.FILE_FLAG_OVERLAPPED, None)
        invalid = ctypes.c_void_p(-1).value
        if not isinstance(handle, int) or handle in (0, invalid):
            # جریان جعلی (غیر عددی) یا شکست واقعی ← بالا می‌رود و به حلقهٔ
            # روش فعلی برمی‌گردیم (هرگز بدون پایش نمی‌مانیم)
            raise OSError(f"CreateFileW برای پوشهٔ پایش ناموفق بود: {_last_error()}")
        self._handle = handle
        try:
            self._event = k32.CreateEventW(None, False, False, None)  # auto-reset
            if not isinstance(self._event, int) or not self._event:
                raise OSError(f"CreateEventW ناموفق بود: {_last_error()}")
            self._buf = ctypes.create_string_buffer(self.BUFFER_SIZE)
            self._returned = ctypes.c_uint32(0)
            self._overlapped = _OVERLAPPED()
            self._overlapped.hEvent = self._event
            self._armed = False
        except Exception:
            self.close()
            raise

    def read_batch(self, timeout_ms=500):
        """تا `timeout_ms` صبر می‌کند.

        خروجی: `None` ← وقت تمام (تغییری نرسیده) · `list[str]` ← نام‌های
        تغییریافته · پرتاب `_ChangeOverflow` ← بافر سیستم‌عامل لبریز شده.
        """
        k32 = self._kernel()
        if not self._armed:
            self._overlapped.Internal = 0
            self._overlapped.InternalHigh = 0
            self._overlapped.Offset = 0
            self._overlapped.OffsetHigh = 0
            ok = k32.ReadDirectoryChangesW(
                self._handle, self._buf, self.BUFFER_SIZE,
                1 if self.recursive else 0, self.NOTIFY_FILTER,
                ctypes.byref(self._returned), ctypes.byref(self._overlapped), None)
            if not ok:
                raise OSError(f"ReadDirectoryChangesW ناموفق بود: {_last_error()}")
            self._armed = True
        result = k32.WaitForSingleObject(self._event, int(timeout_ms))
        if result == self.WAIT_TIMEOUT:
            return None
        if result != self.WAIT_OBJECT_0:
            raise OSError(f"WaitForSingleObject ناموفق بود: {result}")
        transferred = ctypes.c_uint32(0)
        if not k32.GetOverlappedResult(self._handle, ctypes.byref(self._overlapped),
                                       ctypes.byref(transferred), False):
            err = _last_error()
            if err == self.ERROR_NOTIFY_ENUM_DIR:
                raise _ChangeOverflow()
            raise OSError(f"GetOverlappedResult ناموفق بود: {err}")
        self._armed = False
        if transferred.value == 0:
            # صفر بایت ← یا سرریز یا تغییر نامشخص؛ امن‌ترین کار: اسکن کامل
            raise _ChangeOverflow()
        return _parse_change_records(bytes(self._buf[:transferred.value]))

    def close(self):
        """هندل‌ها را آزاد می‌کند (بی‌خطر حتی بدون open)."""
        if self._handle is None and self._event is None:
            return
        k32 = None
        try:
            k32 = self._kernel()
        except Exception:
            logger.debug("kernel unavailable while closing", exc_info=True)
        if self._armed and self._handle is not None and k32 is not None:
            try:
                if hasattr(k32, "CancelIoEx") and self._overlapped is not None:
                    k32.CancelIoEx(self._handle, ctypes.byref(self._overlapped))
                    transferred = ctypes.c_uint32(0)
                    k32.GetOverlappedResult(
                        self._handle, ctypes.byref(self._overlapped),
                        ctypes.byref(transferred), True)
            except Exception:
                logger.debug("CancelIoEx failed", exc_info=True)
            self._armed = False
        for attr in ("_handle", "_event"):
            value = getattr(self, attr)
            if value is not None and k32 is not None:
                try:
                    k32.CloseHandle(value)
                except Exception:
                    logger.debug("CloseHandle failed", exc_info=True)
            setattr(self, attr, None)
        self._armed = False


class FolderWatcher:
    """پوشه را پایش می‌کند و هر فایل .txt که سایزش ثابت شد (نوشتن کامل شد) را برمی‌گرداند.

    ۱.۴۶.۰ — «زیرپوشه‌ها هم بررسی شوند» (درخواست صاحب پروژه: «هر جایی این فایل آمد
    برو بررسی کن و پرینت مربوطش را بگیر»). با ``recursive=True`` همهٔ زیرپوشه‌ها هم
    پیمایش می‌شوند. شناسهٔ هر فایل **مسیر کامل** است (نه فقط نام فایل)، وگرنه دو فایل
    هم‌نام در دو زیرپوشه یکدیگر را «دیده‌شده» می‌کردند و یکی چاپ نمی‌شد.

    ۱.۶۶.۵۰ — منطق «فایل آماده شد؟» در ``_consider`` مشترک شد تا هم پایش کامل
    (``poll_once``) و هم بررسی هدفمند (``check_paths``) دقیقاً یک قانون پایداری
    و ضدتکرار را اجرا کنند.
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
        # ۱.۶۶.۱۴۰: علامت‌گذاری «فایل‌های موجود» روی پوشهٔ بزرگ (بازگشتی) چند ثانیه
        # طول می‌کشد. تا تمام‌شدنش هیچ فایلی «آماده» اعلام نمی‌شود تا فایل قدیمی
        # به‌اشتباه چاپ نشود؛ ولی خودِ ورود هم معطل نمی‌ماند (پس‌زمینه).
        self._marked = threading.Event()
        self._marked.set()
        # ۱.۶۶.۱۴۲: سلامتِ حلقهٔ پایش — اگر یک دور خطا بدهد، کار نمی‌ایستد و
        # خطا این‌جا می‌ماند تا در رابط دیده شود (نه اینکه پایش بی‌صدا بمیرد).
        self.last_error = ""
        self.last_poll_ms = 0.0
        self.poll_count = 0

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

    def _consider(self, key, size, mtime, closed=None):
        """قانون مشترک «فایل پایدار شد و آماده است؟» — خالص روی یک مسیر.

        سایز باید در ``stable_polls + 1`` بررسیِ متوالی ثابت مانده باشد؛
        ``(key, size, mtime)`` قبلاً گزارش شده ← دوباره هرگز (ضد چاپ تکراری).
        خروجی: مسیرِ آماده یا ``None``.
        """
        if not self._marked.is_set():
            return None                     # ۱.۶۶.۱۴۰: هنوز اسکن اولیه تمام نشده
        if (key, size, mtime) in self._emitted:
            return None
        if closed is True and size > 0:
            # ۱.۶۶.۱۴۳: نویسنده فایل را بسته ← همین حالا آماده است؛ بدون
            # انتظارِ «چند پایشِ متوالی». تأخیرِ چاپ از چند ثانیه به ~۰٫۱ ثانیه رسید.
            self._state.pop(key, None)
            self._emitted.add((key, size, mtime))
            return key
        prev = self._state.get(key)
        if prev is None:
            self._state[key] = [size, 1, key]
            return None
        prev_size, count, path = prev
        if size != prev_size:
            self._state[key] = [size, 1, path]
            return None
        count += 1
        self._state[key] = [size, count, path]
        if count >= self.stable_polls + 1:   # ۱ بررسی اول + N پایداری
            self._emitted.add((key, size, mtime))
            del self._state[key]
            return key
        return None

    def poll_once(self):
        """یک دور پایشِ **کامل** (روش فعلی)؛ لیست مسیرهای آماده (جدید و پایدار)."""
        try:
            entries = self._scan()
        except OSError:
            return []
        ready = []
        for key, entry in entries.items():
            try:
                st = entry.stat()
            except OSError:
                continue
            hit = self._consider(key, st.st_size, st.st_mtime,
                                 closed=file_is_closed(key))
            if hit:
                ready.append(hit)
        for key in list(self._state):
            if key not in entries:
                del self._state[key]
        return ready

    def _watches_path(self, path):
        """این مسیر داخل محدودهٔ همین پایش و از نوع گزارش .txt است؟ (بررسی هدفمند)"""
        if not _is_txt(path):
            return False
        try:
            root = os.path.abspath(self.folder)
            target = os.path.abspath(path)
            if os.path.normcase(os.path.commonpath([root, target])) != os.path.normcase(root):
                return False
        except (ValueError, OSError):
            return False                    # درایوهای متفاوت یا مسیر خراب
        if not self.recursive:
            return os.path.normcase(os.path.dirname(target)) == os.path.normcase(root)
        rel = os.path.relpath(target, root)
        parts = rel.split(os.sep)
        return not any(_skip_dir(part) for part in parts[:-1])

    def check_paths(self, paths):
        """بررسی **هدفمند** فقط همان مسیرهای تغییریافته — بدون اسکن کل پوشه.

        پایش رویدادمحور ویندوز از این استفاده می‌کند: با هر رویداد فقط فایلِ
        تغییریافته (و نه همهٔ فایل‌های پوشه) بررسی می‌شود. قانون پایداری سایز و
        ضدتکرار عیناً مثل ``poll_once`` است (از طریق ``_consider``).
        """
        ready = []
        for raw in paths or ():
            key = os.fspath(raw)
            if not self._watches_path(key):
                continue
            try:
                st = os.stat(key)
            except OSError:
                # حذف/تغییر نام شد؛ اگر نیمه‌کاره بود از در انتظارها بیرون می‌آید
                self._state.pop(key, None)
                continue
            hit = self._consider(key, st.st_size, st.st_mtime,
                                 closed=file_is_closed(key))
            if hit:
                ready.append(hit)
        return ready

    @property
    def marking(self):
        """۱.۶۶.۱۴۱: اسکنِ اولیه (علامت‌گذاری فایل‌های موجود) در جریان است؟"""
        return not self._marked.is_set()

    def mark_existing(self, since=None):
        """همهٔ فایل‌های .txt موجود در پوشه را «دیده‌شده» علامت می‌زند تا در پایش
        به‌عنوان فایل جدید چاپ نشوند. فایل‌های قدیمی فقط با دکمهٔ برنامه چاپ می‌شوند.

        ۱.۶۶.۱۴۱: ``since`` = لحظهٔ شروع اسکن. فایلی که **وسطِ** اسکن می‌رسد
        «موجودِ قبلی» نیست و علامت نمی‌خورد تا از دست نرود (چاپ می‌شود).
        """
        cutoff = time.time() if since is None else float(since)
        for key, entry in self._scan().items():
            try:
                st = entry.stat()
            except OSError:
                continue
            if st.st_mtime >= cutoff:
                continue                     # ۱.۶۶.۱۴۱: تازه‌رسیده — نه «موجودِ قبلی»
            self._emitted.add((key, st.st_size, st.st_mtime))

    def mark_existing_async(self):
        """مثل ``mark_existing`` ولی در پس‌زمینه — روی پوشهٔ بزرگ ورود قفل نمی‌شود.

        تا وقتی این کار تمام نشده، ``_consider`` هیچ فایلی را «آماده» اعلام نمی‌کند؛
        پس نه فایل قدیمی چاپ می‌شود و نه فایل تازه از دست می‌رود.
        """
        if not self._marked.is_set():
            return                              # اسکن قبلی هنوز در جریان است
        started = time.time()                   # ۱.۶۶.۱۴۱: مرزِ «موجودِ قبلی»
        self._marked.clear()

        def _run():
            try:
                self.mark_existing(since=started)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
            finally:
                self._marked.set()

        threading.Thread(target=_run, daemon=True,
                         name="watcher-mark-existing").start()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    @property
    def alive(self):
        """۱.۶۶.۱۴۲: بله اگر حلقهٔ پایش هنوز زنده است (یا هنوز شروع نشده)."""
        thread = self._thread
        return bool(thread is None or thread.is_alive())

    def safe_poll(self):
        """یک دور پایش که هرگز استثنا بیرون نمی‌دهد؛ زمان و خطا را ثبت می‌کند."""
        started = time.monotonic()
        try:
            ready = self.poll_once()
            self.last_error = ""
        except Exception as exc:                     # ۱.۶۶.۱۴۲: پایش نباید بمیرد
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.debug("poll failed (kept alive)", exc_info=True)
            ready = []
        finally:
            self.last_poll_ms = (time.monotonic() - started) * 1000.0
            self.poll_count += 1
        return ready

    def _loop(self):
        while not self._stop.is_set():
            ready = self.safe_poll()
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

    **لایهٔ ۱ — هدفمند (۱.۶۶.۵۰):** با `ReadDirectoryChangesW` فقط نام فایل‌های
    تغییریافته می‌آید و فقط همان‌ها با `check_paths` بررسی می‌شوند — با هر رویداد
    به‌جای اسکن کل پوشه. سرریز بافر یا هر خطایی بی‌درنگ به لایهٔ ۲ برمی‌گردد.

    **لایهٔ ۲ — روش فعلی (حفظ‌شده برای بازگشت):** `FindFirstChangeNotificationW`
    + اسکن کامل پوشه تا پایداری — همان رفتار نسخه‌های قبلی.

    **لایهٔ ۳:** polling سبک (`FolderWatcher` با ``poll_interval``) وقتی رویدادی
    در دسترس نیست (غیر ویندوز یا خطای کرنل). مصرف CPU در حالت عادی ≈ صفر است.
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
        # ۱.۶۶.۵۰: لایهٔ هدفمند فقط وقتی API لازم واقعاً وجود داشته باشد
        self._targeted_ok = self._targeted_available()

    # -------- دسترس‌پذیری API ویندوز --------
    @staticmethod
    def _events_available():
        if os.name != "nt":
            return False
        try:
            k32 = ctypes.windll.kernel32
            for name in ("FindFirstChangeNotificationW", "FindNextChangeNotification",
                         "FindCloseChangeNotification", "WaitForSingleObject"):
                getattr(k32, name)
            k32.FindFirstChangeNotificationW.restype = ctypes.c_void_p
            return True
        except Exception:
            return False

    @staticmethod
    def _targeted_available():
        """رویداد هدفمند (`ReadDirectoryChangesW`) روی این سیستم در دسترس است؟"""
        if os.name != "nt":
            return False
        try:
            k32 = ctypes.windll.kernel32
            for name in ("CreateFileW", "ReadDirectoryChangesW", "GetOverlappedResult",
                         "CreateEventW", "CloseHandle", "WaitForSingleObject"):
                getattr(k32, name)
            return True
        except Exception:
            return False

    # -------- همان رابطهٔ FolderWatcher (سازگار با تست‌ها و کد قدیمی) --------
    def poll_once(self):
        return self._inner.poll_once()

    @property
    def marking(self):
        """۱.۶۶.۱۴۱: اسکنِ اولیهٔ پوشه در جریان است؟ (برای پیام «لطفاً منتظر بمانید»)"""
        return self._inner.marking

    @property
    def alive(self):
        """۱.۶۶.۱۴۲: حلقهٔ پایش زنده است؟"""
        thread = self._thread
        return bool(thread is None or thread.is_alive())

    @property
    def last_error(self):
        return self._inner.last_error

    @property
    def last_poll_ms(self):
        return self._inner.last_poll_ms

    def mark_existing(self):
        self._inner.mark_existing()

    def mark_existing_async(self):
        """۱.۶۶.۱۴۰: همان علامت‌گذاری، در پس‌زمینه (پوشهٔ بزرگ ورود را قفل نکند)."""
        self._inner.mark_existing_async()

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
            if self._targeted_ok:
                # لایهٔ ۱: هدفمند — فقط فایل تغییریافته بررسی می‌شود
                try:
                    self._loop_targeted()
                    return
                except Exception:
                    logger.debug("targeted loop failed — current method next",
                                 exc_info=True)
            try:
                # لایهٔ ۲: روش فعلی (اسکن کامل) — بازگشت ایمن
                self._loop_events()
                return
            except Exception:
                logger.debug("event loop failed — polling fallback", exc_info=True)
        # لایهٔ ۳: polling سبک
        while not self._stop.is_set():
            self._emit(self._inner.safe_poll())      # ۱.۶۶.۱۴۲: خطا پایش را نمی‌کشد
            time.sleep(self.poll_interval)

    def _emit(self, ready):
        if ready and self.on_ready:
            for path in ready:
                try:
                    self.on_ready(path)
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    pass

    # -------- لایهٔ ۱: رویدادمحور هدفمند (۱.۶۶.۵۰) --------
    def _loop_targeted(self, stream=None):
        """حلقهٔ هدفمند: هر رویداد ← فقط همان مسیرهای تغییریافته بررسی می‌شوند.

        ``stream`` برای تست‌ها قابل تزریق است (جریان جعلی بدون ویندوز).
        هر خطا از این حلقه بیرون می‌رود تا `_loop` به روش فعلی برگردد.
        """
        if stream is None:
            stream = _ChangeStream(self.folder, self.recursive)
        stream.open()
        try:
            while not self._stop.is_set():
                try:
                    batch = stream.read_batch(500)
                except _ChangeOverflow:
                    # بافر سیستم‌عامل لبریز شد — برای اینکه گزارشی گم نشود:
                    # همان اسکن کاملِ روش قبلی یک‌بار اجرا می‌شود
                    self._settle_full()
                    continue
                if batch:
                    self._settle_targeted(batch)
        finally:
            stream.close()

    def _settle_targeted(self, names):
        """بررسی پایداری فقط همان مسیرهای تغییریافته — بدون اسکن کل پوشه."""
        candidates = set()
        for name in names:
            raw = str(name or "")
            if not raw:
                continue
            candidates.add(raw if os.path.isabs(raw)
                           else os.path.join(self.folder, raw))
        for _ in range(self.settle_cycles):
            if self._stop.is_set():
                return
            self._emit(self._inner.check_paths(candidates))
            candidates = {p for p in candidates if p in self._inner._state}
            if not candidates:
                return                      # همه پایدار/ناپدید شدند
            if self._stop.wait(self.settle_interval):
                return
        # آخرین بررسی (§۱۷۷): نتیجهٔ آخرین چرخه نباید دور ریخته شود
        self._emit(self._inner.check_paths(candidates))

    # -------- لایهٔ ۲: روش فعلی (حفظ‌شده) --------
    def _settle_full(self):
        """اسکن **کامل** پوشه تا پایداری — همان رفتار قبلی (بازگشت ایمن)."""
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
                    self._settle_full()
                elif r != 258:  # WAIT_TIMEOUT
                    raise OSError(f"WaitForSingleObject failed: {r}")
        finally:
            k32.FindCloseChangeNotification(handle)
