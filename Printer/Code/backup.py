# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پشتیبان‌گیری و بازگردانی دیتابیس (تنظیمات + کاربران + تاریخچه)
# Version: 1.48.0
# -------------------------------------------------------------------
"""پشتیبان‌گیری و بازگردانی کل داده‌های برنامه در یک فایل ``.db``.

چرا یک فایل؟ همهٔ چیزهایی که کاربر تنظیم می‌کند (پوشه، پرینتر، متن‌ها، آفست‌ها،
ضدتکرار)، همهٔ کاربران با نقش و سطح دسترسی، و کل تاریخچهٔ چاپ در **همان یک
دیتابیس SQLite** (`config.DB_PATH`) زندگی می‌کنند. تم انتخاب‌شده در فایل جداگانه
است و هنگام ساخت پشتیبان در تصویر دیتابیس ذخیره می‌شود.

۱.۶۶.۵۰ (مورد۲): تنظیمات درایور ویندوز (پرینتر فعال + اندازهٔ کاغذ لحظهٔ
`DEVMODE`) داخل خودِ فایل پشتیبان (جدول `_backup_metadata`) ذخیره می‌شوند و
هنگام بازگردانی به‌صورت «بهترین‌تلاش» روی همان پرینتر اعمال می‌شوند؛ شکستِ
درایور یا نبودِ پرینتر هرگز بازگردانی دیتابیس را خراب نمی‌کند و صریح گزارش
می‌شود. صف پایش (`watch_queue.db`) هم داخل پشتیبان کپی می‌شود، اما کارهای
ناتمام هنگام بازگردانی فقط «نامطمئن» می‌شوند — هرگز «در انتظار» نمی‌شوند تا
بدون تصمیم کاربر چاپِ خودکارِ تکراری رخ ندهد (خطر چاپ تکراری بررسی شده است).

این ماژول هیچ UI ندارد (قانون ۴) و از API رسمی پشتیبان SQLite استفاده می‌کند
(`Connection.backup`) تا حتی وقتی دیتابیس در حالت WAL است، کپی **سازگار** باشد
(کپی خام فایل در WAL می‌تواند داده‌های آخر را جا بگذارد).

نکتهٔ امنیتی: قبل از هر بازگردانی، از دیتابیس فعلی یک نسخهٔ «قبل از بازگردانی»
گرفته می‌شود؛ اگر فایل اشتباهی انتخاب شود، داده‌های قبلی از دست نمی‌روند.
"""
import json
import os
import sqlite3

import db
import tempfile
import time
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
                # ۱.۶۶.۵۰: پرینترِ ثبت‌شدهٔ درایور و تعداد کارهای صف پایش
                # (در پشتیبان‌های قدیمی به‌ترتیب None و 0 هستند)
                "driver": None,
                "queue_jobs": _count(conn, "watch_jobs"),
            }
            try:
                row = conn.execute(
                    "SELECT value FROM _backup_metadata WHERE key='driver'").fetchone()
                if row:
                    report["driver"] = (json.loads(row[0]) or {}).get("printer")
            except (sqlite3.DatabaseError, ValueError):
                report["driver"] = None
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


# ---------------------------------------------------- ۱.۶۶.۵۰ — درایور و صف
def _default_queue_path(db_path):
    """مسیر صف پایش: ``watch_queue.db`` کنار دیتابیس برنامه."""
    folder = os.path.dirname(os.path.abspath(db_path)) if db_path else "."
    return os.path.join(folder or ".", "watch_queue.db")


def _read_kv(path):
    """همهٔ تنظیمات ``kv`` یک دیتابیس را به‌صورت dict برمی‌گرداند."""
    with closing(_connect(path)) as conn:
        return {row["key"]: row["value"]
                for row in conn.execute("SELECT key, value FROM kv")}


def _read_metadata(path, key):
    """مقداری از ``_backup_metadata`` یک فایل پشتیبان؛ None اگر نبود/نخواندنی."""
    try:
        with closing(_connect(path)) as conn:
            row = conn.execute(
                "SELECT value FROM _backup_metadata WHERE key=?", (key,)).fetchone()
    except sqlite3.DatabaseError:
        return None
    if not row:
        return None
    try:
        return json.loads(row[0])
    except ValueError:
        return None


def _import_printing():
    """ماژول درایور چاپ را برمی‌گرداند؛ خارج از ویندوز/هنگام خطا None."""
    try:
        import printing
        return printing
    except Exception:
        return None


def _snapshot_driver(path, db_path, printer_module=None):
    """تنظیمات درایور ویندوز را داخل فایل پشتیبان می‌نویسد (مورد۲).

    چه چیزی ذخیره می‌شود: پرینتر فعالِ تنظیم‌شده در برنامه، اندازهٔ کاغذ
    تنظیم‌شده (kv) و خلاصهٔ `DEVMODE` لحظهٔ بک‌آپ (اطلاعاتی/شفاف‌کننده).
    خروجی: dict ذخیره‌شده یا None اگر پرینتری تنظیم نشده باشد.
    """
    if printer_module is None:
        printer_module = _import_printing()
    try:
        printers = list(printer_module.list_windows_printers() or [])
    except Exception:
        printers = []
    try:
        kv = _read_kv(db_path)
    except sqlite3.DatabaseError:
        kv = {}
    printer = kv.get("printer") or ""
    if not printer:
        return None
    rows = []
    try:
        if printer in printers:
            rows = [list(item) for item in (printer_module.get_devmode_summary() or [])]
    except Exception:
        rows = []
    paper = []
    try:
        paper = list(printer_module.detect_paper_mm() or [])
    except Exception:
        paper = []
    data = {
        "printer": printer,
        "paper_w_mm": kv.get("paper_w_mm", ""),
        "paper_h_mm": kv.get("paper_h_mm", ""),
        "driver_paper": paper,
        "driver_rows": rows,
        "printers_at_backup": printers,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS _backup_metadata "
                     "(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT OR REPLACE INTO _backup_metadata (key, value) "
                     "VALUES (?, ?)", ("driver", json.dumps(data, ensure_ascii=False)))
    return data


def _snapshot_queue(path, queue_db_path):
    """جدول صف پایش را داخل فایل پشتیبان کپی می‌کند؛ تعداد کارها یا None.

    فقط جدولِ خودِ صف کپی می‌شود (نه کل فایلِ صف) تا محتوای پشتیبان اصلی
    دست‌نخورده بماند. اگر صفی وجود نداشته باشد None → پشتیبان قدیمی/بدون صف.
    """
    if not queue_db_path or not os.path.isfile(queue_db_path):
        return None
    src = _connect(queue_db_path)
    try:
        schema = src.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name='watch_jobs'").fetchone()
        if not schema:
            return None
        cursor = src.execute("SELECT * FROM watch_jobs")
        rows = cursor.fetchall()
        columns = [d[0] for d in cursor.description]
        if not rows:
            return 0
        with closing(sqlite3.connect(path)) as dst, dst:
            dst.execute(schema[0])
            placeholders = ",".join("?" * len(columns))
            dst.executemany(
                f"INSERT INTO watch_jobs ({','.join(columns)}) VALUES ({placeholders})",
                [tuple(row) for row in rows])
        return len(rows)
    except sqlite3.DatabaseError:
        return None
    finally:
        src.close()


def _restore_queue(src_path, queue_db_path, info, notes):
    """۱.۶۶.۵۰ (مورد۲): بازگردانی صف پایش — فقط «نامطمئن»، هرگز «در انتظار».

    کارهای pending/running پشتیبان با state=«نامطمئن» برمی‌گردند؛ کارِ تازه‌ترِ
    موجود در صف فعلی با همان امضا دست‌نخورده می‌ماند (ON-conflict سطح امضا).
    هیچ کاری به‌صورت خودکار «در انتظار/در حال اجرا» نمی‌شود ← چاپ خودکارِ
    بدون تصمیم کاربر وجود ندارد. خطا هرگز بازگردانی اصلی را خراب نمی‌کند.
    """
    info.update({"status": "absent", "jobs": 0, "uncertain": 0, "kept_newer": 0})
    try:
        src = _connect(src_path)
        try:
            found = src.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='watch_jobs'").fetchone()
            if not found:
                return                      # پشتیبان قدیمی → بدون صف
            schema = src.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' "
                "AND name='watch_jobs'").fetchone()[0]
            cursor = src.execute("SELECT * FROM watch_jobs")
            rows = cursor.fetchall()
            columns = [d[0] for d in cursor.description]
        finally:
            src.close()
    except sqlite3.DatabaseError:
        return                              # خواندن صف از پشتیبان ممکن نشد

    index = {name: pos for pos, name in enumerate(columns)}
    insert_columns = [c for c in columns if c != "id"]
    placeholders = ",".join("?" * len(insert_columns))
    uncertain = kept = added = 0
    conn = sqlite3.connect(queue_db_path)
    try:
        with conn:                          # یک تراکنش ← اتمیک
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='watch_jobs'").fetchone()
            if not exists:
                conn.execute(schema)
            for row in rows:
                signature = (row[index["watch_root"]], row[index["path"]],
                             row[index["signature"]])
                clash = conn.execute(
                    "SELECT 1 FROM watch_jobs WHERE watch_root=? AND path=? "
                    "AND signature=?", signature).fetchone()
                if clash:
                    kept += 1               # نسخهٔ تازه‌ترِ فعلی حفظ می‌شود
                    continue
                values = [row[index[c]] for c in insert_columns]
                state_pos = insert_columns.index("state")
                if row[index["state"]] in ("pending", "running"):
                    values[state_pos] = "uncertain"
                    # قفلِ اجرای قبلی (روی سیستم/فرآیند دیگر) باطل می‌شود
                    if "claim_token" in insert_columns:
                        values[insert_columns.index("claim_token")] = None
                    uncertain += 1
                conn.execute(
                    f"INSERT INTO watch_jobs ({','.join(insert_columns)}) "
                    f"VALUES ({placeholders})", values)
                added += 1
    except sqlite3.DatabaseError as exc:
        info.update({"status": "failed", "message": str(exc)})
        notes.append(f"؛ بازگردانی صف پایش انجام نشد ({exc})")
        return
    finally:
        conn.close()
    info.update({"status": "restored", "jobs": added, "uncertain": uncertain,
                 "kept_newer": kept})
    if added:
        notes.append(f"؛ صف پایش: {added} کار بازگردانی شد"
                     + (f"؛ {uncertain} کار «نامطمئن» (بدون چاپ خودکار)"
                        if uncertain else ""))


def _restore_driver(db_path, src_path, printer_module, info, notes):
    """۱.۶۶.۵۰ (مورد۲): بازگردانی بهترین‌تلاش تنظیمات درایور (اندازهٔ کاغذ).

    همیشه سه حالت شفاف: applied / skipped (با دلیل) / failed (پیام درایور)؛
    هیچ‌کدام بازگردانی دیتابیس را خراب نمی‌کنند (ok دست نمی‌خورد).
    """
    data = _read_metadata(src_path, "driver")
    if not data:
        info.update({"status": "absent",
                     "message": "در این پشتیبان تنظیمات درایور ثبت نشده "
                                "(ساخته‌شده با نسخهٔ قدیمی‌تر)."})
        return                              # بدون metadata ← بدون پیام در پیام اصلی
    printer = data.get("printer") or ""
    info.update({"status": "skipped", "printer": printer, "message": ""})
    if not printer:
        info["message"] = "پرینتری در پشتیبان ثبت نشده؛ درایور دست نخورد."
        notes.append("؛ " + info["message"])
        return
    try:
        kv = _read_kv(db_path)              # kv بازگردانده‌شده (همان پشتیبان)
        width = float(kv.get("paper_w_mm") or data.get("paper_w_mm") or 0)
        height = float(kv.get("paper_h_mm") or data.get("paper_h_mm") or 0)
    except (sqlite3.DatabaseError, TypeError, ValueError):
        width = height = 0.0
    if width <= 0 or height <= 0:
        info["message"] = ("اندازهٔ کاغذ در پشتیبان ثبت نشده؛ "
                           f"تنظیمات درایور «{printer}» دست نخورد.")
        notes.append("؛ " + info["message"])
        return
    if printer_module is None:
        printer_module = _import_printing()
    if printer_module is None:
        info["message"] = (f"ماژول چاپ در دسترس نیست؛ تنظیمات درایور "
                           f"«{printer}» دست نخورد.")
        notes.append("؛ " + info["message"])
        return
    try:
        available = list(printer_module.list_windows_printers() or [])
    except Exception:
        available = []
    if printer not in available:
        info["message"] = (f"پرینتر «{printer}» روی این سیستم موجود نیست؛ "
                           "تنظیمات درایور دست نخورد (تنظیمات برنامه "
                           "بازگردانده شد).")
        notes.append("؛ " + info["message"])
        return
    try:
        code = printer_module.set_custom_paper_size(printer, width, height)
    except Exception as exc:
        info.update({"status": "failed", "message": str(exc),
                     "width_mm": width, "height_mm": height})
        notes.append(f"؛ بازگردانی تنظیمات درایور انجام نشد ({exc})")
        return
    info.update({"status": "applied", "width_mm": width, "height_mm": height,
                 "code": code,
                 "message": f"اندازهٔ کاغذ {width:g}×{height:g} میلی‌متر روی "
                            f"«{printer}» اعمال شد."})
    notes.append(f"؛ تنظیمات درایور ({printer}: {width:g}×{height:g} میلی‌متر) "
                 "اعمال شد")


def create(db_path, dest_path, printer_module=None, queue_db_path=None):
    """پشتیبان کامل از دیتابیس فعلی در ``dest_path`` می‌سازد.

    ۱.۶۶.۵۰ (مورد۲): علاوه بر دیتابیس، تنظیمات درایور ویندوز و صف پایش هم
    داخل همان فایل ذخیره می‌شوند (در صورت وجود). ``printer_module`` فقط برای
    تست/جایگزینی ماژول درایور است؛ پیش‌فرض import خودکار ماژول چاپ.

    خروجی: dict با ``ok``، ``message``، ``path``، ``users``، ``history``، ``settings``، ``size``
    و در صورت وجود ``driver``/``queue``.
    """
    snapshot = None
    if db.is_server_path(db_path):
        # ۱.۶۶.۵۵ (حالت سرور): اول یک تصویر محلی از سرور می‌گیریم و با همان
        # ادامه می‌دهیم — بقیهٔ جریان پشتیبان کاملاً محلی و دست‌نخورده می‌ماند.
        try:
            fd, snapshot = tempfile.mkstemp(prefix=".ict-server-snap-",
                                            suffix=".db")
            os.close(fd)
            db.export_to_file(snapshot)
            db_path = snapshot
        except Exception as exc:
            if snapshot and os.path.exists(snapshot):
                try:
                    os.remove(snapshot)
                except OSError:
                    pass
            return {"ok": False, "message": f"خواندن از سرور ناموفق بود: {exc}"}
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
        driver = _snapshot_driver(tmp_path, db_path, printer_module)
        queue_jobs = _snapshot_queue(
            tmp_path, queue_db_path or _default_queue_path(db_path))
        report = inspect(tmp_path)
        if not report.get("ok"):
            return {"ok": False, "message": "پشتیبان ساخته نشد: " + report["message"]}
        os.replace(tmp_path, dest_path)
        result = {"ok": True, "message": "پشتیبان ساخته شد.",
                  "path": dest_path, "size": os.path.getsize(dest_path),
                  "users": report["users"], "history": report["history"],
                  "logs": report.get("logs", 0), "witness": report.get("witness", 0),
                  "settings": report["settings"]}
        if driver:
            result["driver"] = driver
        if queue_jobs:
            result["queue"] = {"jobs": queue_jobs}
        return result
    except (sqlite3.DatabaseError, OSError) as exc:
        return {"ok": False, "message": f"پشتیبان ساخته نشد: {exc}"}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        if snapshot and os.path.exists(snapshot):
            try:
                os.remove(snapshot)
            except OSError:
                pass


def safety_copy(db_path):
    """نسخهٔ «قبل از بازگردانی» از دیتابیس فعلی؛ مسیر فایل یا None."""
    folder = os.path.dirname(os.path.abspath(db_path)) or "."
    dest = os.path.join(folder, default_name("ict_printer.before-restore"))
    if db.is_server_path(db_path):
        # ۱.۶۶.۵۵ (حالت سرور): نسخهٔ ایمن = خروجی گرفتن از سرور
        try:
            db.export_to_file(dest)
            _snapshot_theme(dest)
            return dest
        except Exception:
            return None
    if not os.path.isfile(db_path):
        return None
    try:
        _copy_via_backup(db_path, dest)
        _snapshot_theme(dest)
        return dest
    except (sqlite3.DatabaseError, OSError):
        return None


def restore(db_path, src_path, printer_module=None, queue_db_path=None):
    """دیتابیس برنامه را با فایل پشتیبان ``src_path`` جایگزین می‌کند.

    ۱.۶۶.۵۰ (مورد۲): بعد از بازگردانی دیتابیس، صف پایش (فقط «نامطمئن»؛ بدون
    چاپ خودکار) و تنظیمات درایور (بهترین‌تلاش با گزارش شفاف) هم بازگردانی
    می‌شوند. هیچ‌کدام شکستشان بازگردانی اصلی را خراب نمی‌کند.

    خروجی: dict با ``ok``، ``message``، ``safety_path``، ``driver``، ``queue``
    و آمار نسخهٔ بازگردانده‌شده.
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
    if (os.path.isfile(db_path) or db.is_server_path(db_path)) and not safety:
        # بدون نسخهٔ ایمن، ریسک نمی‌کنیم
        return {"ok": False,
                "message": "نسخهٔ ایمن از دیتابیس فعلی ساخته نشد؛ بازگردانی انجام نشد."}

    if db.is_server_path(db_path):
        # ۱.۶۶.۵۵ (حالت سرور): دادهٔ پشتیبان مستقیم روی سرور بازگردانی می‌شود
        # (فایل‌های صف پایش/درایور پایین‌تر همچنان محلی‌اند).
        try:
            res = db.import_from_file(src_path)
        except Exception as exc:
            return {"ok": False, "message": f"بازگردانی انجام نشد: {exc}",
                    "safety_path": safety}
        if isinstance(res, dict) and not res.get("ok"):
            return {"ok": False,
                    "message": res.get("message") or "بازگردانی روی سرور ناموفق بود.",
                    "safety_path": safety}
        after = report
    else:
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

    # ---- ۱.۶۶.۵۰ (مورد۲): صف پایش + تنظیمات درایور (بهترین‌تلاش، گزارش شفاف)
    notes = []
    queue_info = {"status": "absent", "jobs": 0, "uncertain": 0, "kept_newer": 0}
    driver_info = {"status": "absent", "message": ""}
    try:
        _restore_queue(src_path,
                       queue_db_path or _default_queue_path(db_path),
                       queue_info, notes)
    except (sqlite3.DatabaseError, OSError) as exc:
        queue_info = {"status": "failed", "jobs": 0, "uncertain": 0,
                      "kept_newer": 0, "message": str(exc)}
        notes.append(f"؛ بازگردانی صف پایش انجام نشد ({exc})")
    try:
        _restore_driver(db_path, src_path, printer_module, driver_info, notes)
    except (sqlite3.DatabaseError, OSError) as exc:
        driver_info = {"status": "failed", "message": str(exc)}
        notes.append(f"؛ بازگردانی تنظیمات درایور انجام نشد ({exc})")
    # اتصال‌های بالا ممکن است -wal دیتابیس را دوباره ساخته باشند؛ همان
    # پاک‌سازی پایانیِ قبلی ادامه پیدا می‌کند (کپی‌شده قبلاً checkpoint شده).
    _remove_side_files(db_path)

    theme_warning = ""
    if restored_theme is not None:
        try:
            import theme
            theme.set_theme(restored_theme)
        except (ValueError, OSError) as exc:
            theme_warning = f"دیتابیس بازگردانده شد اما بازگردانی تم ناموفق بود: {exc}"
    return {"ok": True,
            "message": (theme_warning or "بازگردانی انجام شد.") + "".join(notes),
            "theme_warning": theme_warning,
            "safety_path": safety, "users": after["users"],
            "history": after["history"], "logs": after.get("logs", 0),
            "witness": after.get("witness", 0), "settings": after["settings"],
            "driver": driver_info, "queue": queue_info}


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
        base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else config.BUNDLE_DIR
    except Exception:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "Backups")


def ensure_daily_backup(db_path, backup_dir=None, keep_days=30, now=None,
                        enabled=True, interval_hours=24):
    """۱.۵۲.۰ و ۱.۵۷.۰: پشتیبان‌گیری خودکار زمان‌بندی‌شده در پوشهٔ برنامه (`Backups/`).

    اگر `enabled=False` باشد، هیچ پشتیبانی نمی‌گیرد.
    `interval_hours`: بازهٔ زمانی به ساعت (۱، ۶، ۱۲، ۲۴=روزانه، ۱۶۸=هفتگی).
    """
    if not enabled or not db_path:
        return None
    if not os.path.isfile(db_path) and not db.is_server_path(db_path):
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
    # پاک‌سازی فایل‌های قدیمی‌تر از keep_days (بر اساس زمان تغییر، نه صرفاً تعداد)
    try:
        if keep_days and keep_days > 0:
            cutoff = moment.timestamp() - (keep_days * 86400)
            for fname in os.listdir(target_dir):
                if (fname.startswith("ict_printer_daily_") or fname.startswith("ict_printer_auto_")) and fname.endswith(".db"):
                    fpath = os.path.join(target_dir, fname)
                    try:
                        if os.path.getmtime(fpath) < cutoff:
                            os.remove(fpath)
                    except OSError:
                        pass
    except OSError:
        pass
    return target
