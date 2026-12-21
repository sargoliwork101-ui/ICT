# -*- coding: utf-8 -*-
"""راه‌اندازی فایل لاگ (A13): به‌جای print خام، logging در فایل.
از `app.py` جدا شد (ماژولارسازی ۲۰۲۶-۱۲-۱۳)؛ رفتار بدون کوچک‌ترین تغییر.
"""
import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logging():
    """راه‌اندازی لاگ فایل در %APPDATA%/ICTAnalyzerPro/app.log (خودکار) و بدون دسترسی"""
    log_dir = os.path.join(os.getenv('APPDATA', os.path.expanduser("~")), "ICTAnalyzerPro")
    try:
        os.makedirs(log_dir, exist_ok=True)
    except OSError:
        return
    root_logger = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        return
    root_logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(os.path.join(log_dir, "app.log"),
                                  maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    root_logger.addHandler(handler)
