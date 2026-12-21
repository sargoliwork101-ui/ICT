# -------------------------------------------------------------------
# Project: ICT Printer
# Module: ساخت خودکار دیتابیس در اولین اجرا (و استفادهٔ دوباره از دیتابیس موجود)
# Version: 1.48.0
# -------------------------------------------------------------------
"""۱.۴۷.۰ (درخواست صاحب پروژه): «برنامه اولین بار که نصب می‌شه خودش دیتابیسشو
می‌سازه؟ اگر نمی‌سازه باید اولین بار بسازه و اگر داشت همونو استفاده کنه.»

پاسخ کد این است: **بله** — جدول‌ها با `CREATE TABLE IF NOT EXISTS` ساخته می‌شوند
و داده‌ها هرگز پاک نمی‌شوند. این ماژول همان کار را یک‌جا، صریح و قابل‌آزمون می‌کند:

* اگر فایل نبود ← ساخته می‌شود (`created=True`).
* اگر بود ← همان استفاده می‌شود و فقط مهاجرت‌های امن (افزودن ستون) اجرا می‌شوند
  (`created=False`) — هیچ ردیفی حذف/بازنویسی نمی‌شود.
* کاربران پیش‌فرض (admin/operator) فقط در دیتابیسِ خالی ساخته می‌شوند.
"""
import os
import sqlite3

import auth
import config
import db
import storage

_REQUIRED_TABLES = ("printed_ids", "events", "kv", "users", "account_events")


def tables_in(db_path):
    """نام جدول‌های موجود در فایل (خالی اگر فایل نباشد/دیتابیس نباشد)."""
    if db.is_server_path(db_path):
        # ۱.۶۶.۵۵ (حالت سرور): جدول‌ها روی سرور زندگی می‌کنند
        try:
            return set(db.server_tables())
        except sqlite3.Error:
            return set()
    if not os.path.isfile(db_path):
        return set()
    try:
        with sqlite3.connect(db_path) as conn:
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    except sqlite3.Error:
        return set()
    return {row[0] for row in rows}


def ensure_database(db_path=None):
    """دیتابیس را می‌سازد یا از موجود استفاده می‌کند؛ خروجی: گزارش فارسی.

    هیچ‌وقت خطا پرتاب نمی‌کند مگر اینکه ساخت فایل واقعاً ممکن نباشد (مثلاً مسیر
    فقط‌خواندنی)؛ در آن حالت `ok=False` و پیام فارسی برمی‌گردد.
    """
    path = str(db_path or config.DB_PATH)
    folder = os.path.dirname(path)
    if db.is_server_path(path):
        # ۱.۶۶.۵۵ (حالت سرور): «وجود» یعنی جدول‌های سرور
        try:
            existed = bool(db.server_tables())
        except sqlite3.Error as exc:
            return {"ok": False, "path": path, "created": False,
                    "message": f"اتصال به سرور ممکن نشد: {exc}"}
    else:
        existed = os.path.isfile(path)
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "path": path, "created": False,
                "message": f"ساخت پوشهٔ دیتابیس ممکن نشد: {exc}"}

    try:
        # هر دو کلاس خودشان جدول‌ها را با IF NOT EXISTS می‌سازند و داده را نگه می‌دارند
        history = storage.PrintHistory(path)
        store = auth.UserStore(path)
        tables = tables_in(path)
        users = len(store.list_users())
        missing = [name for name in _REQUIRED_TABLES if name not in tables]
    except (sqlite3.Error, OSError) as exc:
        return {"ok": False, "path": path, "created": False,
                "message": f"ساخت/باز کردن دیتابیس ممکن نشد: {exc}"}

    created = not existed
    if missing:
        return {"ok": False, "path": path, "created": created,
                "message": "این جدول‌ها ساخته نشدند: " + "، ".join(missing)}
    message = ("دیتابیس تازه ساخته شد — از همین حالا آمادهٔ کار است."
               if created else
               "دیتابیس موجود پیدا شد و همان استفاده می‌شود (داده‌ها دست‌نخورده).")
    return {
        "ok": True,
        "path": path,
        "folder": folder or ".",
        "created": created,
        "tables": sorted(tables),
        "users": users,
        "period_days": history.period_days(),
        "message": message,
    }
