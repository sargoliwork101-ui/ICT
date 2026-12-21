# -------------------------------------------------------------------
# Project: ICT Printer
# Module: ثبت فونت‌های باندل‌شده (Vazirmatn) برای همین پروسس — بدون نصب سیستمی
# Version: 1.48.0
# -------------------------------------------------------------------
"""فونت «وزیرمتن» داخل خود مخزن کنار برنامه است (Printer/Assets/fonts).
روی ویندوز با AddFontResourceEx(FR_PRIVATE) فقط برای این برنامه ثبت می‌شود؛
نیازی به نصب/دانلود روی سیستم کاربر نیست. روی سیستم‌های دیگر فقط وجود فایل بررسی می‌شود.
لایسنس: SIL Open Font License 1.1 (فایل OFL.txt کنار فایل‌ها)."""
import os
import sys

UI_FONT = "Vazirmatn"
_FONT_FILES = ("Vazirmatn-Regular.ttf", "Vazirmatn-Bold.ttf", "Vazirmatn-Medium.ttf")
FR_PRIVATE = 0x10
_BUNDLE_ROOT = getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))
FONT_DIR = os.path.join(_BUNDLE_ROOT, "Assets", "fonts")
_LOADED = []


import logging

logger = logging.getLogger(__name__)

def register_fonts():
    """فونت‌های باندل‌شده را برای همین پروسس ثبت می‌کند؛ تعداد ثبت‌شده را برمی‌گرداند."""
    if sys.platform != "win32":
        return sum(1 for n in _FONT_FILES if os.path.isfile(os.path.join(FONT_DIR, n)))
    try:
        import ctypes
        gdi32 = ctypes.windll.gdi32
    except Exception:
        return 0
    added = 0
    for name in _FONT_FILES:
        path = os.path.join(FONT_DIR, name)
        if not os.path.isfile(path):
            continue
        try:
            if gdi32.AddFontResourceExW(path, FR_PRIVATE, 0):
                _LOADED.append(path)
                added += 1
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
    return added


def unregister_fonts():
    """فونت‌های ثبت‌شده را آزاد می‌کند (هنگام خروج برنامه صدا زده می‌شود)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        gdi32 = ctypes.windll.gdi32
        for path in list(_LOADED):
            try:
                gdi32.RemoveFontResourceExW(path, FR_PRIVATE, 0)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        _LOADED.clear()
    except Exception:
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
