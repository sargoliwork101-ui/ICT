# -*- coding: utf-8 -*-
"""مدیریت پوشه‌های ردیابی‌شده (A8) — وضعیت در سطح برنامه.
از `app.py` جدا شد (ماژولارسازی ۲۰۲۶-۱۲-۱۳)؛ رفتار بدون تغییر.
همهٔ ماژول‌ها همین یک نمونهٔ `TRACKED_FOLDERS` را می‌بینند.
"""
import logging
import os

logger = logging.getLogger(__name__)

TRACKED_FOLDERS = []


def is_tracked_file(filepath, folders=None):
    """آیا فایل داخل یکی از پوشه‌های ردیابی‌شده است؟ (A8 — منطق خالص و قابل تست)

    با `os.path.realpath` از فرار symlink و با `os.path.commonpath` از حملهٔ پیشوندی
    جلوگیری می‌شود (مثلاً `/d/reports_evil` در برابر پوشهٔ `/d/reports` پذیرفته نمی‌شود).
    """
    folders = TRACKED_FOLDERS if folders is None else folders
    if not filepath or not folders:
        return False
    abs_path = os.path.realpath(filepath)
    for folder in folders:
        base = os.path.realpath(folder)
        try:
            if os.path.commonpath([abs_path, base]) == base:
                return True
        except ValueError:
            continue  # درایوهای مختلف در ویندوز
    return False


def load_saved_path(db):
    """بازیابی آخرین مسیر ذخیره‌شده از دیتابیسِ داده‌شده (خواندنی)."""
    try:
        saved_path = db.get_config('last_path')
        if saved_path and os.path.exists(saved_path):
            TRACKED_FOLDERS.clear()
            TRACKED_FOLDERS.append(saved_path)
    except Exception:
        logger.exception("load_saved_path failed")
