# -------------------------------------------------------------------
# Project: ICT Printer
# Module: لاگ فایلی برنامه (A13/A14)
# Version: 1.66.54
# -------------------------------------------------------------------
"""تنظیم لاگ فایلی ICT Printer — فقط یک‌بار در شروعِ نقطهٔ ورود صدا زده می‌شود.

فایل لاگ: `%APPDATA%/ICTPrinter/app.log` (چرخشی، ۱MB × ۳ نسخه).
سطح DEBUG تا همهٔ استثناهای بلعیده‌شده در فایل ثبت شوند؛
هیچ پیامی به کنسول/صفحه اضافه نمی‌شود (قانون ۳ — ظاهر دست‌نخورده).
"""
import os
import logging
from logging.handlers import RotatingFileHandler


def setup(log_dir=None):
    """نصب هاندل فایل روی ریشهٔ لاگ پایتون؛ idempotent (چندبار صدا زدن بی‌اثر)."""
    target = log_dir or _default_log_dir()
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return root
    try:
        os.makedirs(target, exist_ok=True)
    except OSError:
        return root
    root.setLevel(logging.DEBUG)
    handler = RotatingFileHandler(os.path.join(target, "app.log"),
                                  maxBytes=1_000_000, backupCount=3,
                                  encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    root.addHandler(handler)
    return root


def _default_log_dir():
    import config
    return config.APP_DATA_DIR
