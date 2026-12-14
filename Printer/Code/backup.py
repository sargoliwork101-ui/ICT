# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پشتیبان‌گیری و بازگردانی دیتابیس (تنظیمات + کاربران + تاریخچه)
# Version: 1.48.0
# -------------------------------------------------------------------
"""پشتیبان‌گیری و بازگردانی کل داده‌های برنامه در یک فایل ``.db``.

چرا یک فایل؟ همهٔ چیزهایی که کاربر تنظیم می‌کند (پوشه، پرینتر، متن‌ها، آفست‌ها،
ضدتکرار)، همهٔ کاربران با نقش و سطح دسترسی، و کل تاریخچهٔ چاپ در **همان یک
دیتابیس SQLite** (`config.DB_PATH`) زندگی می‌کنند. تم انتخاب‌شده در فایل جداگانه
است و هنگام ساخت پشتیبان در تصویر دیتابیس ذخیره می‌شود. صف کارهای در انتظار و
تنظیمات درایور ویندوز جزو این پشتیبان نیستند.

این ماژول هیچ UI ندارد (قانون ۴) و از API رسمی پشتیبان SQLite استفاده می‌کند
(`Connection.backup`) تا حتی وقتی دیتابیس در حالت WAL است، کپی **سازگار** باشد
(کپی خام فایل در WAL می‌تواند داده‌های آخر را جا بگذارد).

نکتهٔ امنیتی: قبل از هر بازگردانی، از دیتابیس فعلی یک نسخهٔ «قبل از بازگردانی»
گرفته می‌شود؛ اگر فایل اشتباهی انتخاب شود، داده‌های قبلی از دست نمی‌روند.
"""
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime

# جدول‌هایی که هر دیتابیس واقعی این برنامه باید داشته باشد
REQUIRED_TABLES = ("kv", "events", "users")


def default_name(prefix="ict_printer_backup"):
    """نام پیشنهادی فایل پشتیبان با تاریخ و ساعت."""
    return f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.db"


def _connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _count(conn, table):
    try:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    except sqlite3.DatabaseError:
        return 0


def inspect(path):
    """بررسی می‌کند فایل یک دیتابیس سالم این برنامه است یا نه.

    خروجی: dict با کلیدهای ``ok``، ``message`` و در صورت سالم بودن
    ``users``/``history``/``settings``/``size``/``mtime``.
    """
    if not path or not os.path.isfile(path):
        return {"ok": False, "message": "فایل پیدا نشد."}
    try:
        conn = _connect(path)
        try:
            names = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            missing = [t for t in REQUIRED_TABLES if t not in names]
            if missing:
                return {"ok": False,
                        "message": "این فایل پشتیبان ICT Printer نیست "
                                   f"(جدول‌های {', '.join(missing)} را ندارد)."}
            report = {
                "ok": True,
                "message": "فایل معتبر است.",
                "users": _count(conn, "users"),
                "history": _count(conn, "events"),
                "logs": _count(conn, "account_events"),
                "witness": _count(conn, "witness_samples"),
                "settings": _count(conn, "kv"),
                "size": os.path.getsize(path),
                "mtime": datetime.fromtimestamp(os.path.getmtime(path)),
            }
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        return {"ok": False, "message": "فایل یک دیتابیس سالم نیست (خراب یا ناشناخته)."}
    return report


def _copy_via_backup(src_path, dst_path):
    """کپی سازگار SQLite (WAL-safe) از src به dst."""
    src = _connect(src_path)
    try:
        dst = sqlite3.connect(dst_path)
        try:
            with dst:
                src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _prepare_for_replace(db_path):
    """دیتابیس فعلی را برای جایگزینی فایل آماده می‌کند.

    اول WAL را در فایل اصلی خالی می‌کنیم (در غیر این صورت حذف ``-wal`` می‌تواند
    «disk I/O error» بدهد) و ژورنال را موقتاً به حالت عادی برمی‌گردانیم؛
    اتصال بعدی برنامه خودش دوباره WAL می‌کند.
    """
    if os.path.isfile(db_path):
        try:
            conn = sqlite3.connect(db_path)
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("PRAGMA journal_mode=DELETE")
            finally:
                conn.close()
        except sqlite3.DatabaseError:
            pass   # فایل فعلی خراب/قفل است؛ ادامه با حذف فایل‌های کنارگذر
    _remove_side_files(db_path)


def _remove_side_files(db_path):
    """فایل‌های کنارگذر WAL را پاک می‌کند (وقتی هیچ اتصالی باز نیست امن است)."""
    for suffix in ("-wal", "-shm"):
        side = db_path + suffix
        try:
            if os.path.exists(side):
                os.remove(side)
        except OSError:
            pass   # اگر ویندوز اجازه نداد، SQLite خودش کنار می‌آید


def _snapshot_theme(path):
    """تم بیرون دیتابیس فقط در نسخهٔ پشتیبان ذخیره می‌شود، نه در دادهٔ زنده."""
    import theme
    selected = theme.current_name()
    with closing(_connect(path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS _backup_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT OR REPLACE INTO _backup_metadata (key, value) VALUES (?, ?)",
                     ("theme", selected))


def _backup_theme(path):
    """نسخه‌های قدیمی بدون اطلاعات تم را بدون حدس‌زدن قبول می‌کنیم."""
    with closing(_connect(path)) as conn, conn:
        found = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='_backup_metadata'").fetchone()
        if not found:
            return None
        row = conn.execute("SELECT value FROM _backup_metadata WHERE key=?", ("theme",)).fetchone()
        return row[0] if row else None


def create(db_path, dest_path):
    """پشتیبان کامل از دیتابیس فعلی در ``dest_path`` می‌سازد.

    خروجی: dict با ``ok``، ``message``، ``path``، ``users``، ``history``، ``settings``، ``size``.
    """
    if not db_path or not os.path.isfile(db_path):
        return {"ok": False, "message": "دیتابیس برنامه پیدا نشد."}
    dest_path = os.path.abspath(dest_path)
    if os.path.abspath(db_path) == dest_path:
        return {"ok": False, "message": "فایل پشتیبان نمی‌تواند خودِ دیتابیس برنامه باشد."}
    tmp_path = None
    try:
        folder = os.path.dirname(dest_path) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".ict-backup-", suffix=".db", dir=folder)
        os.close(fd)
        _copy_via_backup(db_path, tmp_path)
        _snapshot_theme(tmp_path)
        report = inspect(tmp_path)
        if not report.get("ok"):
            return {"ok": False, "message": "پشتیبان ساخته نشد: " + report["message"]}
        os.replace(tmp_path, dest_path)
        return {"ok": True, "message": "پشتیبان ساخته شد.",
                "path": dest_path, "size": os.path.getsize(dest_path),
                "users": report["users"], "history": report["history"],
                "logs": report.get("logs", 0), "witness": report.get("witness", 0),
                "settings": report["settings"]}
    except (sqlite3.DatabaseError, OSError) as exc:
        return {"ok": False, "message": f"پشتیبان ساخته نشد: {exc}"}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def safety_copy(db_path):
    """نسخهٔ «قبل از بازگردانی» از دیتابیس فعلی؛ مسیر فایل یا None."""
    if not os.path.isfile(db_path):
        return None
    folder = os.path.dirname(os.path.abspath(db_path)) or "."
    dest = os.path.join(folder, default_name("ict_printer.before-restore"))
    try:
        _copy_via_backup(db_path, dest)
        _snapshot_theme(dest)
        return dest
    except (sqlite3.DatabaseError, OSError):
        return None


def restore(db_path, src_path):
    """دیتابیس برنامه را با فایل پشتیبان ``src_path`` جایگزین می‌کند.

    خروجی: dict با ``ok``، ``message``، ``safety_path`` و آمار نسخهٔ بازگردانده‌شده.
    """
    src_path = os.path.abspath(src_path)
    db_path = os.path.abspath(db_path)
    if src_path == db_path:
        return {"ok": False, "message": "همین دیتابیس برنامه انتخاب شده است؛ کاری لازم نیست."}
    report = inspect(src_path)
    if not report.get("ok"):
        return {"ok": False, "message": "بازگردانی انجام نشد: " + report["message"]}

    try:
        restored_theme = _backup_theme(src_path)
    except (sqlite3.DatabaseError, OSError) as exc:
        return {"ok": False, "message": f"خواندن تنظیمات پشتیبان ناموفق بود: {exc}"}
    safety = safety_copy(db_path)
    if os.path.isfile(db_path) and not safety:
        # بدون نسخهٔ ایمن، ریسک نمی‌کنیم
        return {"ok": False,
                "message": "نسخهٔ ایمن از دیتابیس فعلی ساخته نشد؛ بازگردانی انجام نشد."}

    try:
        # ۱.۵۷.۱ (رفع ریشه‌ای بازگردانی در حالت WAL روی ویندوز):
        # به‌جای os.replace که در ویندوز ممکن است با فایل -wal قدیمی تداخل کند
        # و رکوردهای تاریخچه/لاگ را از بین ببرد، از API رسمی SQLite (src.backup(dst))
        # مستقیم روی دیتابیس مقصد استفاده می‌کنیم و سپس WAL را checkpoint می‌کنیم.
        _prepare_for_replace(db_path)
        _copy_via_backup(src_path, db_path)
        try:
            conn = sqlite3.connect(db_path)
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("PRAGMA journal_mode=DELETE")
            finally:
                conn.close()
        except sqlite3.DatabaseError:
            pass
        _remove_side_files(db_path)
    except (sqlite3.DatabaseError, OSError) as exc:
        return {"ok": False, "message": f"بازگردانی انجام نشد: {exc}",
                "safety_path": safety}

    after = inspect(db_path)
    _remove_side_files(db_path)
    if not after.get("ok"):
        return {"ok": False,
                "message": "فایل روی دیتابیس نوشته شد ولی خواندنش ناموفق بود؛ "
                           f"از نسخهٔ ایمن استفاده کنید: {safety}",
                "safety_path": safety}

    theme_warning = ""
    if restored_theme is not None:
        try:
            import theme
            theme.set_theme(restored_theme)
        except (ValueError, OSError) as exc:
            theme_warning = f"دیتابیس بازگردانده شد اما بازگردانی تم ناموفق بود: {exc}"
    return {"ok": True, "message": theme_warning or "بازگردانی انجام شد.",
            "theme_warning": theme_warning,
            "safety_path": safety, "users": after["users"],
            "history": after["history"], "logs": after.get("logs", 0),
            "witness": after.get("witness", 0), "settings": after["settings"]}


def describe(report):
    """خلاصهٔ فارسی برای نمایش در پیام/برچسب."""
    if not report.get("ok"):
        return report.get("message", "")
    logs_part = f" · {report['logs']} لاگ" if "logs" in report else ""
    wit_part = f" · {report['witness']} شاهد" if "witness" in report else ""
    return (f"{report['users']} کاربر · {report['history']} رکورد تاریخچه"
            f"{logs_part}{wit_part} · "
            f"{report['settings']} تنظیم · {report['size'] / 1024:.0f} کیلوبایت")


def daily_backup_dir():
    """پوشهٔ پشتیبان‌های روزانهٔ خودکار در کنار برنامه (`Backups/`)."""
    import sys
    try:
        import config
        base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else config.BASE_DIR
    except Exception:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "Backups")


def ensure_daily_backup(db_path, backup_dir=None, keep_days=30, now=None,
                        enabled=True, interval_hours=24):
    """۱.۵۲.۰ و ۱.۵۷.۰: پشتیبان‌گیری خودکار زمان‌بندی‌شده در پوشهٔ برنامه (`Backups/`).

    اگر `enabled=False` باشد، هیچ پشتیبانی نمی‌گیرد.
    `interval_hours`: بازهٔ زمانی به ساعت (۱، ۶، ۱۲، ۲۴=روزانه، ۱۶۸=هفتگی).
    """
    if not enabled or not db_path or not os.path.isfile(db_path):
        return None
    try:
        hours = max(1, int(interval_hours or 24))
    except (TypeError, ValueError):
        hours = 24
    target_dir = backup_dir or daily_backup_dir()
    os.makedirs(target_dir, exist_ok=True)
    moment = now or datetime.now()
    if hours == 24:
        filename = f"ict_printer_daily_{moment:%Y%m%d}.db"
        target = os.path.join(target_dir, filename)
        if not os.path.isfile(target):
            res = create(db_path, target)
            if not res.get("ok"):
                return None
    else:
        # بررسی آخرین پشتیبان خودکار موجود بر اساس mtime
        try:
            existing = [
                os.path.join(target_dir, f) for f in os.listdir(target_dir)
                if (f.startswith("ict_printer_daily_") or f.startswith("ict_printer_auto_"))
                and f.endswith(".db")
            ]
            if existing:
                latest = max(existing, key=os.path.getmtime)
                age_sec = moment.timestamp() - os.path.getmtime(latest)
                if age_sec < hours * 3600:
                    return latest
        except OSError:
            pass
        filename = f"ict_printer_auto_{moment:%Y%m%d_%H%M}.db"
        target = os.path.join(target_dir, filename)
        res = create(db_path, target)
        if not res.get("ok"):
            return None
    # پاک‌سازی فایل‌های قدیمی‌تر از keep_days
    try:
        files = sorted(
            f for f in os.listdir(target_dir)
            if (f.startswith("ict_printer_daily_") or f.startswith("ict_printer_auto_"))
            and f.endswith(".db"))
        if keep_days and len(files) > keep_days:
            for old in files[:-keep_days]:
                try:
                    os.remove(os.path.join(target_dir, old))
                except OSError:
                    pass
    except OSError:
        pass
    return target
