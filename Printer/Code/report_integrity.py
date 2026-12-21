# -------------------------------------------------------------------
# Project: ICT Printer
# Module: «آیا فایل گزارش کامل نوشته شده است؟» — بدون هیچ مکثِ ثابت
# Version: 1.66.83
# -------------------------------------------------------------------
"""۱.۶۶.۸۳ (خواستهٔ صاحب پروژه): «برای فایل وقتی لیبل می‌گیری چرا باید دوباره هم
بگیری؟» — گزارشِ نیمه‌نوشته نباید هیچ لیبلی چاپ کند.

دو نشانهٔ عینی و بدون حدس بررسی می‌شود (هیچ مکثِ ۱.۵ یا ۲ ثانیه‌ای اضافه نمی‌شود):

1. **آخرین خطِ ناتمام**: فایلی که برنامهٔ ICT در حال نوشتنش است، آخرین خطش تمام
   نشده است؛ یعنی متن با newline تمام نمی‌شود. چنین فایلی ناقص است.
2. **فایلِ باز**: اگر برنامهٔ دیگری (ICT) هنوز فایل را برای نوشتن باز دارد، در
   ویندوز تلاش برای باز کردنِ انحصاری با «شریک‌شدن صفر» خطای
   ``ERROR_SHARING_VIOLATION`` می‌دهد؛ یعنی نوشتن تمام نشده است.

اگر فایل «قفل‌شده» بود ولی متنش کامل بود، دلیلی برای صبر نیست: نوشتن دیگر
تغییری نمی‌دهد. پروندهٔ کاملاً نوشته‌شده (که دستهٔ فایلش بسته است و متن با
newline تمام می‌شود) **بی‌درنگ** چاپ می‌شود — رفتار قبلی دست نمی‌خورد.

این ماژول به tkinter/دیتابیس وابسته نیست (قانون ۴).
"""

import os

# پیام فارسیِ «چرا چاپ نشد» — در تاریخچه و کارت پایش نشان داده می‌شود
REASON_UNFINISHED_LINE = ("فایل گزارش هنوز کامل نوشته نشده است (آخرین خط ناتمام است)؛ "
                          "به‌محض کامل‌شدن خودکار چاپ می‌شود")
REASON_FILE_OPEN = ("برنامهٔ دیگر هنوز این فایل گزارش را باز دارد (در حال نوشتن است)؛ "
                    "به‌محض بسته‌شدن خودکار چاپ می‌شود")


def _ends_with_newline(text):
    return text.endswith("\n") or text.endswith("\r")


def file_in_use(path):
    """ویندوز: آیا برنامهٔ دیگری این فایل را برای نوشتن باز نگه داشته است؟

    غیرویندوز (تست/لینوکس) و هر خطای غیرمنتظره ← ``False`` (هیچ‌وقت جلوی چاپ
    گرفته نمی‌شود؛ فقط نشانهٔ قطعیِ «در حال نوشتن» باعث صبر می‌شود).
    """
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.HANDLE]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        GENERIC_READ = 0x80000000
        OPEN_EXISTING = 3
        FILE_ATTRIBUTE_NORMAL = 0x80
        ERROR_SHARING_VIOLATION = 32
        invalid = ctypes.c_void_p(-1).value

        handle = kernel32.CreateFileW(str(path), GENERIC_READ, 0, None,
                                      OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None)
        if handle is None or handle == invalid:
            return ctypes.get_last_error() == ERROR_SHARING_VIOLATION
        kernel32.CloseHandle(handle)
        return False
    except Exception:
        return False


def incomplete_reason(text, path=None):
    """دلیلِ فارسیِ ناقص‌بودن، یا رشتهٔ خالی اگر فایل کامل است."""
    if text is None or text == "":
        return ""
    if not _ends_with_newline(text):
        return REASON_UNFINISHED_LINE
    if path is not None and file_in_use(path):
        return REASON_FILE_OPEN
    return ""
