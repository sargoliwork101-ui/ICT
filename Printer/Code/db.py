# -------------------------------------------------------------------
# Project: ICT Printer
# Module: دروازهٔ واحد دیتابیس — محلی (SQLite) یا سرور (MySQL/MariaDB)
# Version: 1.66.55
# -------------------------------------------------------------------
"""ماژول مستقل دیتابیس (درخواست صاحب پروژه، ۱.۶۶.۵۵).

مدل کار:
- **محلی (پیش‌فرض):** همان SQLite همیشگی — هیچ رفتاری عوض نمی‌شود.
- **سرور:** MySQL/MariaDB روی شبکهٔ داخلی؛ انتخاب با دکمه‌های تب «دیتابیس»
  در تنظیمات (فقط ادمین) انجام می‌شود و پیش‌فرض همیشه «محلی» است.

نکتهٔ کلیدی «ماژول مستقل»: همهٔ درخواست‌های دیتابیس از همین فایل رد می‌شوند
(``db.connect``)؛ بقیهٔ برنامه نمی‌داند داده‌ها کجاست. در حالت سرور، این
ماژول SQL را برای MySQL ترجمه می‌کند (نام‌ها، پرکننده‌ها، DDL) و خطاهای
درایور را به همان خطاهای sqlite3 برمی‌گرداند تا بقیهٔ کد دست‌نخورده بماند.

تنظیمات اتصال در فایل JSON کنار خودِ دیتابیس (``db_config.json``) نگهداری
می‌شود — بیرون از دیتابیس، چون برای انتخاب دیتابیس باید قبل از باز کردنش
محلش را بدانیم.
"""
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime

import config

DEFAULTS = {
    "mode": "local",      # local | server
    "host": "",
    "port": 3306,
    "user": "",
    "password": "",
    "name": "ict_printer",
}

# کشِ سادهٔ فایل تنظیمات (فقط برای مسیر پیش‌فرض) تا هر بارِ باز شدن اتصال
# مجبور به خواندن JSON نباشیم؛ با تغییر mtime باطل می‌شود.
_CACHE = {"path": None, "mtime": -1.0, "cfg": None}

# وقتی True باشد، حتی مسیر اصلی هم محلی وصل می‌شود — برای ساختِ فایلِ مقصد
# در export_to_file (که خودِ DB_PATH است و نباید وسطِ ساختن، به سرور برود).
_FORCE_LOCAL = False


def default_config():
    """تنظیمات پیش‌فرض: حالت محلی — هیچ سروری لازم نیست."""
    return dict(DEFAULTS)


def _config_path():
    return os.path.join(config.APP_DATA_DIR, "db_config.json")


def load_config(cfg_path=None):
    """خواندن تنظیمات دیتابیس؛ فایل خراب/غایب = پیش‌فرض‌ها (محلی)."""
    explicit = cfg_path is not None
    path = cfg_path or _config_path()
    cfg = default_config()
    try:
        if not explicit:
            mtime = os.path.getmtime(path)
            if _CACHE["path"] == path and _CACHE["mtime"] == mtime \
                    and _CACHE["cfg"] is not None:
                return dict(_CACHE["cfg"])
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in DEFAULTS:
                if key in data and data[key] is not None:
                    cfg[key] = data[key]
        cfg["mode"] = "server" if str(cfg.get("mode")) == "server" else "local"
        cfg["port"] = int(cfg.get("port") or 3306)
    except (OSError, ValueError, TypeError):
        cfg = default_config()
    if not explicit:
        try:
            _CACHE.update(path=path, mtime=os.path.getmtime(path), cfg=dict(cfg))
        except OSError:
            _CACHE.update(path=None, mtime=-1.0, cfg=None)
    return cfg


def save_config(cfg, cfg_path=None):
    """ذخیرهٔ تنظیمات (اتومیک از طریق فایل موقت + جایگزینی)."""
    path = cfg_path or _config_path()
    merged = default_config()
    for key, value in (cfg or {}).items():
        if key in DEFAULTS and value is not None:
            merged[key] = value
    merged["mode"] = "server" if str(merged.get("mode")) == "server" else "local"
    try:
        merged["port"] = int(merged.get("port") or 3306)
    except (TypeError, ValueError):
        merged["port"] = 3306
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(merged, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    _CACHE.update(path=None, mtime=-1.0, cfg=None)
    return merged


def is_server_path(path, cfg=None):
    """آیا این مسیر = دیتابیس اصلیِ برنامه در حالت سرور؟

    فقط مسیر اصلی به سرور می‌رود؛ فایل پشتیبان، صف پایش و فایل‌های موقت
    همیشه محلی می‌مانند.
    """
    if cfg is None:
        cfg = load_config()
    if str(cfg.get("mode")) != "server":
        return False
    try:
        return os.path.abspath(str(path or "")) == os.path.abspath(config.DB_PATH)
    except (OSError, ValueError):
        return False


# ---------------------------------------------------------------- ترجمهٔ SQL
_STRING_RE = re.compile(r"('(?:[^']|'')*')")   # گروهِ گرفته‌شده تا re.split رشته‌ها را نگه دارد


def translate(sql):
    """ترجمهٔ SQLite → MySQL (فقط در حالت سرور).

    قواعد:
    - ``?`` → ``%s`` (پرکنندهٔ pymysql) — بیرون از رشته‌های متنی.
    - ``INSERT OR IGNORE`` → ``INSERT IGNORE``؛ ``INSERT OR REPLACE`` → ``REPLACE``.
    - upsert قدیمی SQLite (``ON CONFLICT ... excluded``) → ``ON DUPLICATE KEY UPDATE``.
    - نام ستون ``key`` (کلمهٔ رزرو شدهٔ MySQL) → با گیومهٔ معکوس.
    - DDL: ``TEXT``های دارای DEFAULT → VARCHAR، بقیه → MEDIUMTEXT،
      کلید اصلی TEXT → VARCHAR(191)، ``AUTOINCREMENT`` → ``AUTO_INCREMENT``.
    """
    if not sql:
        return sql
    head = _STRING_RE.sub(" ", sql).lstrip()
    is_ddl = bool(re.match(r"(CREATE|ALTER)\s+(TABLE|INDEX|UNIQUE)", head, re.I))

    def _upsert(match):
        pairs = []
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if "=" in piece:
                column = piece.split("=", 1)[0].strip()
                pairs.append(f"{column}=VALUES({column})")
            elif piece:
                pairs.append(piece)
        return "ON DUPLICATE KEY UPDATE " + ", ".join(pairs)

    def fix(segment):
        segment = segment.replace("?", "%s")   # پرکنندهٔ pymysql (بیرون از رشته‌ها)
        segment = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT IGNORE INTO",
                         segment, flags=re.I)
        segment = re.sub(r"\bINSERT\s+OR\s+REPLACE\s+INTO\b", "REPLACE INTO",
                         segment, flags=re.I)
        segment = re.sub(
            r"ON\s+CONFLICT\s*\([^)]*\)\s+DO\s+UPDATE\s+SET\s+"
            r"([^,]+(?:\s*,\s*[^,]+)*)",
            _upsert, segment, flags=re.I)
        if is_ddl:
            segment = re.sub(r"\bAUTOINCREMENT\b", "AUTO_INCREMENT",
                             segment, flags=re.I)
            segment = re.sub(r"\b(\w+)\s+TEXT\s+PRIMARY\s+KEY\b",
                             r"`\1` VARCHAR(191) PRIMARY KEY",
                             segment, flags=re.I)
            segment = re.sub(r"\bTEXT\s+NOT\s+NULL\s+DEFAULT\b",
                             "VARCHAR(1000) NOT NULL DEFAULT",
                             segment, flags=re.I)
            segment = re.sub(r"\bTEXT\s+NOT\s+NULL\b", "MEDIUMTEXT NOT NULL",
                             segment, flags=re.I)
            segment = re.sub(r"\bTEXT\s+DEFAULT\b", "VARCHAR(1000) DEFAULT",
                             segment, flags=re.I)
            segment = re.sub(r"\bTEXT\b", "MEDIUMTEXT", segment, flags=re.I)
        # «key» کلمهٔ رزروشدهٔ MySQL است (قبلاً گیومه‌خورده را دست نمی‌زنیم)
        segment = re.sub(r"(?<!`)key(?!`)", "`key`", segment)
        return segment

    parts = _STRING_RE.split(sql)
    for index in range(0, len(parts), 2):   # زوج‌ها بیرون از رشته‌اند
        parts[index] = fix(parts[index])
    return "".join(parts)


# ---------------------------------------------------------------- اتصال سرور
class _EmptyCursor:
    """برای PRAGMA های بی‌اثر — چیزی نمی‌فرستیم، خالی برمی‌گردانیم."""

    rowcount = 0
    lastrowid = None
    description = None

    def fetchall(self):
        return []

    def fetchone(self):
        return None

    def close(self):
        return None


class ServerConnection:
    """اتصال MySQL با رفتارِ سازگار با sqlite3 (برای بقیهٔ برنامه)."""

    def __init__(self, raw, pymysql_module):
        self._conn = raw
        self._pm = pymysql_module
        self.row_factory = None   # بی‌اثر — ردیف‌ها dict می‌شوند

    # -- ابزار --
    def _cursor(self):
        return self._conn.cursor(self._pm.cursors.DictCursor)

    def _map(self, exc):
        err = self._pm.err
        if isinstance(exc, err.IntegrityError):
            return sqlite3.IntegrityError(str(exc))
        if isinstance(exc, err.OperationalError):
            return sqlite3.OperationalError(str(exc))
        if isinstance(exc, err.MySQLError):
            return sqlite3.DatabaseError(str(exc))
        return None

    def _pragma(self, text):
        match = re.match(r"PRAGMA\s+table_info\(\s*(\w+)\s*\)", text, re.I)
        if match:
            cursor = self._cursor()
            cursor.execute(
                "SELECT column_name AS name, column_type AS type, "
                "is_nullable AS notnull, column_default AS dflt_value, "
                "IF(extra='auto_increment',1,0) AS pk "
                "FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = %s",
                (match.group(1),))
            return cursor
        if re.match(r"PRAGMA\s+integrity_check", text, re.I):
            cursor = self._cursor()
            cursor.execute("SELECT 'ok' AS ok")
            return cursor
        # بقیهٔ PRAGMA ها (WAL، cache و…) در سرور معنا ندارند — بی‌اثر
        return _EmptyCursor()

    # -- رابط sqlite3 --
    def execute(self, sql, args=None):
        text = str(sql or "").strip()
        if text.upper().startswith("PRAGMA"):
            return self._pragma(text)
        translated = translate(text)
        try:
            cursor = self._cursor()
            cursor.execute(translated, args)
            return cursor
        except Exception as exc:            # noqa: BLE001 — نگاشت به خطای sqlite3
            mapped = self._map(exc)
            if mapped is not None:
                raise mapped from None
            raise

    def executemany(self, sql, seq):
        try:
            cursor = self._cursor()
            cursor.executemany(translate(str(sql or "")), seq)
            return cursor
        except Exception as exc:            # noqa: BLE001
            mapped = self._map(exc)
            if mapped is not None:
                raise mapped from None
            raise

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        try:
            self._conn.close()
        except Exception:                   # noqa: BLE001
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            try:
                self._conn.commit()
            except Exception:               # noqa: BLE001
                pass
        else:
            try:
                self._conn.rollback()
            except Exception:               # noqa: BLE001
                pass
        return False


def _pymysql():
    try:
        import pymysql
        if pymysql is None:
            raise ImportError("pymysql is None")
        return pymysql
    except ImportError as exc:
        raise ImportError(
            "بستهٔ pymysql نصب نیست یا بارگذاری نشد "
            "(برای حالت سرور لازم است): " + str(exc)) from exc


def _server_conn(cfg=None):
    """اتصال به سرور؛ خطاهای درایور → خطاهای sqlite3 (بقیهٔ کد دست‌نخورده)."""
    cfg = cfg or load_config()
    pm = _pymysql()
    try:
        raw = pm.connect(
            host=str(cfg.get("host") or ""),
            port=int(cfg.get("port") or 3306),
            user=str(cfg.get("user") or ""),
            password=str(cfg.get("password") or ""),
            database=str(cfg.get("name") or ""),
            connect_timeout=5,
            charset="utf8mb4",
            autocommit=False,
        )
    except Exception as exc:                # noqa: BLE001 — نگاشت به sqlite3
        mapped = None
        try:
            err = pm.err
            if isinstance(exc, err.IntegrityError):
                mapped = sqlite3.IntegrityError(str(exc))
            elif isinstance(exc, err.OperationalError):
                mapped = sqlite3.OperationalError(str(exc))
            elif isinstance(exc, err.MySQLError):
                mapped = sqlite3.DatabaseError(str(exc))
        except Exception:                   # noqa: BLE001
            mapped = None
        if mapped is None:
            mapped = sqlite3.OperationalError(f"اتصال به سرور ناموفق: {exc}")
        raise mapped from None
    return ServerConnection(raw, pm)


def connect(path):
    """دروزهٔ ورودی همهٔ کدها: محلی → SQLite همیشگی؛ مسیر اصلی در حالت سرور → سرور."""
    if not _FORCE_LOCAL and is_server_path(path):
        return _server_conn(load_config())
    return sqlite3.connect(path)


def server_tables(cfg=None):
    """نام جدول‌های موجود روی سرور."""
    conn = _server_conn(cfg or load_config())
    try:
        cursor = conn.execute(
            "SELECT table_name AS name FROM information_schema.tables "
            "WHERE table_schema = DATABASE()")
        return [str(row.get("name") or "") for row in cursor.fetchall() if row]
    finally:
        conn.close()


# ---------------------------------------------------------------- تست اتصال
def test_connection(cfg=None):
    """«تست اتصال» تب دیتابیس — بدون ذخیرهٔ هیچ چیزی."""
    cfg = dict(cfg or load_config())
    if str(cfg.get("mode")) != "server":
        if os.path.isfile(config.DB_PATH):
            return {"ok": True, "mode": "local",
                    "message": "حالت محلی — فایل دیتابیس موجود است."}
        return {"ok": False, "mode": "local",
                "message": "حالت محلی — فایل دیتابیس هنوز ساخته نشده است."}
    missing = [label for key, label in (("host", "آدرس سرور"),
                                        ("user", "نام کاربری"),
                                        ("name", "نام دیتابیس"))
               if not str(cfg.get(key) or "").strip()]
    if missing:
        return {"ok": False, "message": "اطلاعات سرور کامل نیست: "
                                        + "، ".join(missing)}
    try:
        pm = _pymysql()
    except ImportError as exc:
        return {"ok": False, "message": str(exc)}
    conn = None
    try:
        conn = pm.connect(
            host=str(cfg.get("host") or ""),
            port=int(cfg.get("port") or 3306),
            user=str(cfg.get("user") or ""),
            password=str(cfg.get("password") or ""),
            database=str(cfg.get("name") or ""),
            connect_timeout=5,
            charset="utf8mb4",
        )
        cursor = conn.cursor()
        cursor.execute("SELECT VERSION()")
        row = cursor.fetchone()
        version = ""
        if row:
            version = row[0] if not isinstance(row, dict) else (
                row.get("v") or row.get("VERSION()") or "")
        return {"ok": True, "mode": "server",
                "version": str(version or "—"),
                "message": f"اتصال برقرار شد (MySQL {version})."}
    except Exception as exc:                # noqa: BLE001 — پیام فارسی + متن خطا
        return {"ok": False, "message": f"اتصال ناموفق: {exc}"}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:               # noqa: BLE001
                pass


# ---------------------------------------------------------------- انتقال داده
def _row_hash(record, columns):
    """هشِ محتوای یک ردیف (بدون ستون ``id``) — برای ادغام بدون تکرار."""
    payload = repr(tuple(record.get(column) for column in columns))
    return hashlib.sha1(payload.encode("utf-8", "surrogatepass")).hexdigest()


def _local_rows(src, table):
    cursor = src.execute(f'SELECT * FROM "{table}"')
    columns = [item[0] for item in (cursor.description or [])]
    return columns, cursor.fetchall()


def _safety_export(cfg, reason="server-backup"):
    """قبل از بازنویسی سرور، خروجیِ فعلی سرور را محلی نگه می‌داریم."""
    folder = os.path.dirname(os.path.abspath(config.DB_PATH)) or "."
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(folder, f"ict_printer.{reason}-{stamp}.db")
    export_to_file(dest, cfg=cfg)
    return dest


def export_to_file(dest_path, cfg=None):
    """سرور → یک فایل SQLite محلی (برای پشتیبان/برگشت به محلی)."""
    global _FORCE_LOCAL
    cfg = cfg or load_config()
    if os.path.exists(dest_path):
        os.remove(dest_path)
    # اسکیمای محلی را همان کدهای خود برنامه می‌سازند (DDL بومی، بدون ترجمه)؛
    # پرچم محلی-اجباری چون مقصد ممکن است خودِ DB_PATH باشد (حالت سرور).
    import storage as _storage
    import auth as _auth
    previous_force = _FORCE_LOCAL
    _FORCE_LOCAL = True
    try:
        _storage.PrintHistory(dest_path)
        _auth.UserStore(dest_path)
    finally:
        _FORCE_LOCAL = previous_force
    local = sqlite3.connect(dest_path)
    tables, total = [], 0
    try:
        with local:
            # جدول‌های تازه‌ساخته را خالی می‌کنیم تا فقط دادهٔ سرور بیاید
            names = [row[0] for row in local.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'").fetchall()]
            for table in names:
                local.execute(f'DELETE FROM "{table}"')
            conn = _server_conn(cfg)
            try:
                tables = [str(row.get("name") or "")
                          for row in conn.execute(
                              "SELECT table_name AS name FROM "
                              "information_schema.tables "
                              "WHERE table_schema = DATABASE()").fetchall()
                          if row]
                for table in tables:
                    columns, rows = _local_rows_from_server(conn, table)
                    if not columns:
                        continue
                    quoted = ", ".join(f'"{c}"' for c in columns)
                    marks = ", ".join(["?"] * len(columns))   # مقصد = SQLite
                    payload = [tuple(row.get(c) for c in columns) for row in rows]
                    if payload:
                        # درج در فایلِ مقصد (محلی) — نه روی خودِ سرور
                        local.executemany(
                            f'INSERT INTO "{table}" ({quoted}) VALUES ({marks})',
                            payload)
                        total += len(payload)
                conn.commit()
            finally:
                conn.close()
        return {"ok": True, "tables": len(tables), "rows": total}
    finally:
        local.close()


def _local_rows_from_server(conn, table):
    cursor = conn.execute(f"SELECT * FROM `{table}`")
    columns = [item[0] for item in (cursor.description or [])]
    if not columns:
        # دیتای خالی — ستون‌ها را از information_schema می‌گیریم
        info = conn.execute(
            "SELECT column_name AS name FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = %s", (table,))
        columns = [str(row.get("name") or "") for row in info.fetchall() if row]
        return columns, []
    return columns, cursor.fetchall()


def import_from_file(src_path, cfg=None, safety=True):
    """یک فایل SQLite → سرور: ساخت جدول + **ادغام** داده‌ها (۱.۶۶.۵۶).

    قاعدهٔ صاحب پروژه: هر جابجایی دو سمت را یکی می‌کند — ردیف‌های تازه
    «تهِ» جدول مقصد اضافه می‌شوند، ردیف‌های هم‌شکل و کلیدهای تکراری حفظ
    می‌شوند و هیچ‌چیز پاک نمی‌شود. اگر مقصد پُر باشد و ``safety=True``
    باشد، اول خروجی فعلیِ مقصد به‌صورت فایل امن محلی نگه داشته می‌شود.
    """
    cfg = cfg or load_config()
    if not os.path.isfile(src_path):
        return {"ok": False, "message": "فایل مبدأ دیتابیس پیدا نشد."}
    src = sqlite3.connect(src_path)
    safety_path = ""
    try:
        tables = [row[0] for row in src.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'").fetchall()]
        conn = _server_conn(cfg)
        try:
            existing = {str(row.get("name") or "")
                        for row in conn.execute(
                            "SELECT table_name AS name FROM "
                            "information_schema.tables "
                            "WHERE table_schema = DATABASE()").fetchall()
                        if row}
            if safety and existing:
                safety_path = _safety_export(cfg)
            added = kept = 0
            for table in tables:
                ddl_row = src.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' "
                    "AND name=?", (table,)).fetchone()
                if ddl_row and ddl_row[0]:
                    ddl = str(ddl_row[0])
                    # sqlite_master متن را بدون IF NOT EXISTS می‌نویسد؛ اضافه
                    # می‌کنیم تا جدولِ موجودِ سرور خطای تکراری نگیرد.
                    if not re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS",
                                     ddl, re.I):
                        ddl = re.sub(r"CREATE\s+TABLE\s+",
                                     "CREATE TABLE IF NOT EXISTS ", ddl,
                                     count=1, flags=re.I)
                    conn.execute(translate(ddl))
                columns, rows = _local_rows(src, table)
                if not columns:
                    continue
                # ستون‌های مشترک مبدأ/مقصد؛ «id» خودکار است (مقصد می‌سازد)
                probe = conn.execute(f"SELECT * FROM `{table}` LIMIT 0")
                dst_columns = [item[0] for item in (probe.description or [])]
                shared = [c for c in columns if c in dst_columns] or columns
                insert_cols = [c for c in shared if c != "id"] or shared
                # ادغام (۱.۶۶.۵۶): ردیفِ هم‌شکل حفظ می‌شود، تازه‌ها اضافه —
                # «هر جابجایی دو سرور را یکی کند و چیزی از دست نرود.»
                have = set()
                for old in conn.execute(f"SELECT * FROM `{table}`").fetchall():
                    have.add(_row_hash(dict(old), insert_cols))
                payload = []
                for row in rows:
                    record = dict(zip(columns, tuple(row)))
                    digest = _row_hash(record, insert_cols)
                    if digest in have:
                        kept += 1
                        continue
                    have.add(digest)
                    payload.append(tuple(record.get(c) for c in insert_cols))
                if not payload:
                    continue
                quoted = ", ".join(f"`{c}`" for c in insert_cols)
                marks = ", ".join(["%s"] * len(insert_cols))
                sql = f"INSERT INTO `{table}` ({quoted}) VALUES ({marks})"
                try:
                    conn.executemany(sql, payload)
                    added += len(payload)
                except sqlite3.IntegrityError:
                    # کلید تکراری → نسخهٔ مقصد می‌ماند؛ ردیف‌به‌ردیف ادامه
                    for values in payload:
                        try:
                            conn.execute(sql, values)
                            added += 1
                        except sqlite3.IntegrityError:
                            kept += 1
            for index_row in src.execute(
                    "SELECT sql FROM sqlite_master WHERE type='index' "
                    "AND sql IS NOT NULL").fetchall():
                try:
                    conn.execute(translate(str(index_row[0])))
                except sqlite3.Error:
                    pass    # ایندکس تکراری/ناسازگار مانع انتقال نمی‌شود
            conn.commit()
        finally:
            conn.close()
        return {"ok": True, "tables": len(tables), "added": added,
                "kept": kept, "safety_path": safety_path}
    except sqlite3.Error as exc:
        return {"ok": False, "message": f"انتقال انجام نشد: {exc}"}
    finally:
        src.close()


def migrate(target, cfg=None, backup=True):
    """انتقال بین محلی و سرور — با بک‌آپ و ادغام (۱.۶۶.۵۶).

    جابجایی بین سرورها (تأییدیه‌های کاربر در UI):
      ۱) اگر بک‌آپ خواسته شد، اول نسخهٔ امن از سرورِ فعلی گرفته می‌شود
         (و همان، مبدأِ انتقال است — فایل کهنه محلی هرگز مبدأ نیست).
      ۲) انتقال = «ادغام» با سرور جدید: تازه‌ها اضافه، موجود‌ها حفظ.
    """
    target = "server" if str(target).lower() == "server" else "local"
    if target == "server":
        cfg = dict(cfg or load_config())
        cfg["mode"] = "server"
        check = test_connection(cfg)
        if not check.get("ok"):
            return {"ok": False,
                    "message": "ابتدا اتصال را درست کنید — " +
                               str(check.get("message") or "")}
        current = load_config()
        source_path = ""
        source_backup = ""
        temp_source = False
        if str(current.get("mode")) == "server":
            # جابجایی بین سرورها: مبدأ = خروجیِ زندهٔ سرور فعلی
            if backup:
                try:
                    source_backup = _safety_export(current,
                                                   reason="before-switch")
                except Exception as exc:    # noqa: BLE001
                    return {"ok": False,
                            "message": "بک‌آپ سرور فعلی گرفته نشد؛ "
                                       f"جابجایی انجام نشد: {exc}"}
                source_path = source_backup
            else:
                import tempfile as _tempfile
                fd, source_path = _tempfile.mkstemp(prefix=".ict-switch-",
                                                    suffix=".db")
                os.close(fd)
                temp_source = True
                try:
                    export_to_file(source_path, cfg=current)
                except Exception as exc:    # noqa: BLE001
                    try:
                        os.remove(source_path)
                    except OSError:
                        pass
                    return {"ok": False,
                            "message": "خواندن از سرور فعلی ناموفق بود؛ "
                                       f"جابجایی انجام نشد: {exc}"}
        else:
            if not os.path.isfile(config.DB_PATH):
                return {"ok": False,
                        "message": "فایل دیتابیس محلی پیدا نشد؛ برنامه را "
                                   "یک‌بار به‌صورت محلی اجرا کنید."}
            source_path = config.DB_PATH
        try:
            result = import_from_file(source_path, cfg=cfg)
        finally:
            if temp_source and source_path and os.path.exists(source_path):
                try:
                    os.remove(source_path)
                except OSError:
                    pass
        if not result.get("ok"):
            return result
        save_config(cfg)
        message = (f"انتقال و ادغام انجام شد — {result.get('added', 0)} "
                   f"ردیف تازه اضافه شد، {result.get('kept', 0)} ردیف از "
                   "قبل موجود حفظ شد.")
        if source_backup:
            message += f" — بک‌آپ سرور قبلی: {source_backup}"
        if result.get("safety_path"):
            message += f" — نسخهٔ امن سرور مقصد: {result['safety_path']}"
        return {"ok": True,
                "message": message,
                "note": "برای اعمال کامل، برنامه را یک‌بار ببندید و دوباره "
                        "باز کنید.",
                "source_backup": source_backup,
                **{k: v for k, v in result.items() if k != "ok"}}
    # برگشت به محلی
    cfg = load_config()
    safety_path = ""
    if os.path.isfile(config.DB_PATH):
        folder = os.path.dirname(os.path.abspath(config.DB_PATH)) or "."
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safety_path = os.path.join(
            folder, f"ict_printer.before-return-{stamp}.db")
        try:
            import shutil
            shutil.copy2(config.DB_PATH, safety_path)
        except OSError:
            safety_path = ""
    try:
        result = export_to_file(config.DB_PATH, cfg=cfg)
    except Exception as exc:                # noqa: BLE001
        return {"ok": False, "message": f"بازگشت به محلی انجام نشد: {exc}"}
    if not result.get("ok"):
        return result
    new_cfg = load_config()
    new_cfg["mode"] = "local"
    save_config(new_cfg)
    return {"ok": True,
            "message": "به دیتابیس محلی برگشتید "
                       f"({result.get('tables', 0)} جدول، "
                       f"{result.get('rows', 0)} ردیف).",
            "safety_path": safety_path,
            **{k: v for k, v in result.items() if k != "ok"}}


def state():
    """وضعیت فعلی برای تب «دیتابیس» (بدون تماس شبکه)."""
    cfg = load_config()
    return {
        "mode": cfg.get("mode", "local"),
        "host": cfg.get("host", ""),
        "port": cfg.get("port", 3306),
        "user": cfg.get("user", ""),
        "password": cfg.get("password", ""),
        "name": cfg.get("name", ""),
        "db_path": config.DB_PATH,
        "local_exists": os.path.isfile(config.DB_PATH),
        "config_path": _config_path(),
    }
