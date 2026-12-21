# -------------------------------------------------------------------
# Project: ICT Printer
# Module: احراز هویت — کاربران، نقش‌ها (admin|operator)، کد کاربر، رمزهای هش‌شده
# Version: 1.48.0
# -------------------------------------------------------------------

from contextlib import contextmanager
import hashlib
import os
import re
import secrets
import sqlite3

import db
from datetime import datetime

import dedup
import permissions as perms

_ITERATIONS = 200_000
_ROLES = perms.ROLES
_ROLE_FA = perms.ROLE_LABELS

# رویدادهای حساب (لاگ ورود/خروج و تغییرات) — برچسب فارسی برای نمایش
ACTION_LABELS = {
    "login_ok": "ورود موفق",
    "login_fail": "ورود ناموفق",
    "logout": "خروج",
    "password_change": "تغییر رمز",
    "user_create": "ساخت کاربر",
    "user_update": "ویرایش کاربر",
    "user_delete": "حذف کاربر",
    "dup_denied": "رد چاپ تکراری",
    "dup_declined": "انصراف از چاپ تکراری",
    "dup_printed": "چاپ تکراری موفق",
    "dup_print_failed": "خطای چاپ تکراری",
}
ACTIONS = tuple(ACTION_LABELS)


def action_label(action):
    return ACTION_LABELS.get(action, action or "")


def _users_ddl():
    """DDL جدول کاربران با CHECK نقش‌های فعلی (برای Migration نقش‌های تازه)."""
    roles_sql = ", ".join("'%s'" % role for role in _ROLES)
    return f"""CREATE TABLE IF NOT EXISTS users(
                username TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK(role IN ({roles_sql})),
                salt TEXT NOT NULL,
                hash TEXT NOT NULL,
                code TEXT NOT NULL DEFAULT '',
                permissions TEXT NOT NULL DEFAULT '',
                dedup_parts TEXT,
                dup_quota_daily INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL)"""

# قواعد نام کاربری و «کد» (کدی که ادمین به هر کاربر می‌دهد و با {user} روی لیبل چاپ می‌شود)
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
CODE_MAX_LEN = 32
PASSWORD_MIN_LEN = 4
QUOTA_MAX = 999
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_quota(value):
    """مقدار «سهمیهٔ روزانهٔ چاپ تکراری» → عدد صحیح ۰..۹۹۹.

    - ``None`` → ``None`` یعنی «دست نخورد» (در ویرایش).
    - خالی/۰ → صفر یعنی «این قابلیت را ندارد».
    - ارقام فارسی/عربی هم پذیرفته می‌شوند؛ نامعتبر → ValueError با پیام فارسی.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("سهمیهٔ چاپ تکراری باید عدد صحیح بین ۰ تا ۹۹۹ باشد")
    if isinstance(value, int):
        number = value
    else:
        raw = str(value).strip().translate(_FA_DIGITS)
        if raw == "":
            number = 0
        else:
            try:
                number = int(raw)
            except ValueError:
                raise ValueError(
                    "سهمیهٔ چاپ تکراری باید عدد صحیح بین ۰ تا ۹۹۹ باشد")
    if not 0 <= number <= QUOTA_MAX:
        raise ValueError("سهمیهٔ چاپ تکراری باید عدد صحیح بین ۰ تا ۹۹۹ باشد")
    return number

_DEFAULT_USERS = [
    ("admin", "admin", "admin"),        # هشدار: پیش‌فرض است؛ باید در اولین ورود عوض شود
    ("operator", "operator", "operator"),
]


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt_hex), _ITERATIONS).hex()


@contextmanager
def _connect(db_path):
    # ۱.۶۶.۵۵: از دروازهٔ واحد — محلی SQLite یا سرور در حالت سرور
    conn = db.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------- «آخرین کاربر»
# درخواست صاحب پروژه: صفحهٔ ورود باید کاربر قبلی را یادش باشد (حداقل نام کاربری).
LAST_USER_KEY = "last_login_user"


def remembered_username(db_path):
    """نام کاربری آخرین ورود موفق (برای پیش‌پر کردن صفحهٔ ورود).

    اول از جدول ``kv`` خوانده می‌شود؛ اگر نبود (نسخه‌های قدیمی)، آخرین «ورود موفق»
    از ``account_events``. هر خطایی → رشتهٔ خالی (صفحهٔ ورود خالی باز می‌شود، نه کرش).
    """
    db_path = str(db_path or "")
    if not db_path or (not db.is_server_path(db_path) and not os.path.exists(db_path)):
        return ""
    try:
        with _connect(db_path) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?",
                               (LAST_USER_KEY,)).fetchone()
        if row and str(row["value"]).strip():
            return normalize_username(row["value"]) or ""
    except sqlite3.Error:
        pass
    try:
        with _connect(db_path) as conn:
            row = conn.execute("SELECT username FROM account_events WHERE action='login_ok' "
                               "ORDER BY id DESC LIMIT 1").fetchone()
        if row and str(row["username"]).strip():
            return normalize_username(row["username"]) or ""
    except sqlite3.Error:
        pass
    return ""


def remember_username(db_path, username):
    """نام کاربری آخرین ورود موفق را برای دفعهٔ بعد ذخیره می‌کند.

    عمداً **رمز** ذخیره نمی‌شود؛ فقط نام کاربری. خروجی: موفق؟
    """
    username = normalize_username(username)
    if not username or not str(db_path or "") or validate_username(username):
        return False
    try:
        with _connect(db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS kv("
                         "key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute("INSERT INTO kv(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (LAST_USER_KEY, username))
        return True
    except sqlite3.Error:
        return False


def log_login_failure(db_path, username, reason):
    """یک خط در login_debug.log می‌نویسد تا ریشهٔ مشکل از راه دور پیدا شود. رمز هرگز لاگ نمی‌شود."""
    try:
        log_path = os.path.join(os.path.dirname(db_path), "login_debug.log")
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} "
                     f"db={db_path} username={username!r} reason={reason}\n")
    except OSError:
        pass


def log_login_startup(db_path):
    """مسیر دیتابیس را در ابتدای هر نشست لاگ می‌کند (برای مقایسه با مسیر reset_users)."""
    try:
        log_path = os.path.join(os.path.dirname(db_path), "login_debug.log")
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} === run db={db_path} ===\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# اعتبارسنجی (توابع خالص — بدون UI و بدون دیتابیس)
# ---------------------------------------------------------------------------

def normalize_username(value):
    return (value or "").strip()


def normalize_code(value):
    """کد کاربر را تمیز می‌کند؛ فاصله‌های اضافی حذف می‌شوند."""
    return " ".join(str(value or "").split())


def validate_username(value):
    """پیام خطای فارسی یا None اگر درست باشد."""
    username = normalize_username(value)
    if not username:
        return "نام کاربری را وارد کنید."
    if not USERNAME_PATTERN.match(username):
        return "نام کاربری باید ۳ تا ۳۲ کاراکتر و فقط شامل حروف انگلیسی، عدد، نقطه، خط تیره یا زیرخط باشد."
    return None


def validate_code(value):
    """کد اختیاری است؛ اگر داده شد حداکثر ۳۲ کاراکتر و بدون کاراکتر کنترلی باشد."""
    code = normalize_code(value)
    if not code:
        return None
    if len(code) > CODE_MAX_LEN:
        return "کد حداکثر ۳۲ کاراکتر می‌تواند باشد."
    if any(ord(ch) < 32 for ch in code):
        return "کد نباید کاراکتر کنترلی (مثل Tab یا شکست خط) داشته باشد."
    return None


def validate_password(value, confirm=None):
    """رمز حداقل ۴ کاراکتر؛ اگر confirm داده شد باید یکسان باشد."""
    if not value:
        return "رمز عبور را وارد کنید."
    if len(value) < PASSWORD_MIN_LEN:
        return "رمز عبور باید حداقل ۴ کاراکتر باشد."
    if confirm is not None and value != confirm:
        return "تکرار رمز جدید یکسان نیست."
    return None


def role_label(role):
    return _ROLE_FA.get(role, role or "")


class UserStore:
    """مدیریت کاربران در همان دیتابیس SQLite برنامه (کاملاً آفلاین)."""

    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with _connect(db_path) as conn:
            conn.execute(_users_ddl())
            # Migration امن: ستون «کد» برای دیتابیس‌های قدیمی (بدون پاک‌کردن داده)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
            if "code" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN code TEXT NOT NULL DEFAULT ''")
            # Migration امن: ستون «سطح دسترسی» برای دیتابیس‌های قدیمی (بدون پاک‌کردن داده)
            if "permissions" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN permissions TEXT NOT NULL DEFAULT ''")
            # Migration امن (۱.۳۳.۰): ستون «بخش‌های شناسهٔ تکرار PASS» برای هر کاربر.
            # NULL = تنظیم‌نشده؛ کاربران قدیمی از تنظیمات کلی قبلی برنامه پر می‌شوند
            # تا رفتارشان عوض نشود.
            if "dedup_parts" not in columns:
                conn.execute("ALTER TABLE users ADD COLUMN dedup_parts TEXT")
            # Migration (مورد جدید صاحب پروژه): سهمیهٔ روزانهٔ چاپ تکراری —
            # ۰ = این قابلیت را ندارد؛ بیشتر از صفر = سقفِ لیبل تکراری در روز.
            if "dup_quota_daily" not in columns:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN dup_quota_daily INTEGER NOT NULL DEFAULT 0")
            self._seed_dedup_parts(conn)
            # هر ردیف قدیمی که خالی است، پیش‌فرض نقش خودش را می‌گیرد
            for row in conn.execute("SELECT username, role FROM users WHERE permissions=''"):
                conn.execute("UPDATE users SET permissions=? WHERE username=?",
                             (perms.serialize(perms.defaults_for(row["role"])),
                              row["username"]))
            # Migration نقش‌های تازه (۱.۳۲.۰): جدول قدیمی CHECK دو‌نقشی دارد و اجازهٔ
            # INSERT نقش‌های تعمیرات/نت/کیفیت را نمی‌دهد → بازسازی امن با حفظ همهٔ داده‌ها
            self._migrate_roles(conn)
            # Migration (۱.۶۶.۵۴، ریز کردن دسترسی‌ها): «چاپ» دیگر پیش‌فرض
            # اپراتور نیست — یک‌بار از همهٔ ردیف‌های موجود برداشته می‌شود؛ علامت
            # در user_meta می‌ماند (پشتیبان کامل همین جدول را می‌برد) تا بعداً
            # ادمین بتواند برای فرد خاصی دوباره چاپ را روشن کند.
            conn.execute("""CREATE TABLE IF NOT EXISTS user_meta(
                key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
            if not conn.execute(
                    "SELECT 1 FROM user_meta WHERE key='operator_print_v146'"
            ).fetchone():
                for row in conn.execute(
                        "SELECT username, permissions FROM users "
                        "WHERE role='operator'").fetchall():
                    kept = perms.serialize(
                        k for k in perms.parse(row["permissions"]) if k != "print")
                    if kept != (row["permissions"] or ""):
                        conn.execute(
                            "UPDATE users SET permissions=? WHERE username=?",
                            (kept, row["username"]))
                conn.execute("INSERT OR REPLACE INTO user_meta(key, value) "
                             "VALUES('operator_print_v146', '1')")
            # جدول «لاگ ورود/رویدادهای حساب» (۱.۳۲.۰)
            conn.execute("""CREATE TABLE IF NOT EXISTS account_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                action TEXT NOT NULL,
                actor TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL)""")
            # ۱.۶۶.۱۱۰ (اصلاح باگ اسم تکراری): قبلاً همین نامِ idx_events_user
            # برای account_events درخواست می‌شد؛ چون storage.py آن را روی events
            # ساخته بود، IF NOT EXISTS بی‌صدا رد می‌کرد و این جدول **هیچ ایندکسی
            # نداشت** (لاگ ورود اسکن کامل می‌شد). حالا ایندکس با نام درست و روی
            # همان عبارتِ کوئری‌ها (LOWER(username)) ساخته می‌شود — بدون تغییر منطق.
            try:
                conn.execute("""CREATE INDEX IF NOT EXISTS idx_account_events_user_lower
                                ON account_events(LOWER(username), id DESC)""")
            except Exception:
                pass      # حالت سرور (MySQL) ایندکسِ عبارتی ندارد
        self.ensure_default_users()

    # -- نقش‌ها و لاگ ورود ------------------------------------------------
    @staticmethod
    def _migrate_roles(conn):
        """اگر CHECK جدول قدیمی فقط admin/operator باشد، جدول را امن بازسازی می‌کند."""
        if not isinstance(conn, sqlite3.Connection):
            return False   # حالت سرور: اسکیما همیشه از کدِ تازه ساخته می‌شود
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
                           ).fetchone()
        sql = (row["sql"] or "") if row else ""
        if not sql or not perms.ROLES or all(role in sql for role in perms.ROLES):
            return False
        # همهٔ ستون‌های موجود کپی می‌شوند (ستون‌های تازه‌تر مثل dedup_parts هم از دست نروند)
        columns = ", ".join(row["name"] for row in conn.execute("PRAGMA table_info(users)"))
        conn.execute("ALTER TABLE users RENAME TO users_old_roles")
        conn.execute(_users_ddl())
        conn.execute(f"INSERT INTO users({columns}) SELECT {columns} FROM users_old_roles")
        conn.execute("DROP TABLE users_old_roles")
        return True

    @staticmethod
    def _seed_dedup_parts(conn):
        """کاربرانی که ستون‌شان NULL است را از تنظیمات کلی قبلی پر می‌کند.

        تنظیمات قبلی در جدول ``kv`` همان دیتابیس با کلید ``dedup_parts`` (یا
        ``dedup_mode`` خیلی قدیمی) بود؛ اگر نبود، پیش‌فرض تاریخی برنامه.
        """
        rows = conn.execute("SELECT COUNT(*) c FROM users WHERE dedup_parts IS NULL"
                            ).fetchone()
        if not rows or not rows["c"]:
            return False
        try:
            kv = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM kv")}
        except sqlite3.Error:      # جدول kv هنوز ساخته نشده
            kv = {}
        if "dedup_parts" in kv and str(kv["dedup_parts"]).strip() != "":
            values = dedup.parse(kv["dedup_parts"])
        elif "dedup_mode" in kv and str(kv["dedup_mode"]).strip():
            values = dedup.from_legacy_mode(kv["dedup_mode"])
        else:
            values = dedup.DEFAULT
        conn.execute("UPDATE users SET dedup_parts=? WHERE dedup_parts IS NULL",
                     (dedup.serialize(values),))
        return True

    def dedup_parts_for(self, username):
        """بخش‌های شناسهٔ تکرار PASS این کاربر (فهرست؛ خالی = ضدتکرار خاموش)."""
        user = self.get_user(username)
        if user is None:
            return list(dedup.DEFAULT)
        return list(user["dedup_parts"])

    def dedup_parts_global(self):
        """اجتماع قدیمیِ تنظیم‌ها (برای سازگاری ابزارهای نگهداری؛ نه پردازش چاپ).

        مسیرهای چاپ باید از ``dedup_parts_for(username)`` استفاده کنند تا تیک‌های
        هر حساب مستقل بمانند و خاموش‌بودن یک حساب، ضدتکرار همان حساب را خاموش کند.
        """
        with _connect(self.db_path) as conn:
            rows = conn.execute("SELECT dedup_parts FROM users").fetchall()
        if not rows:
            return list(dedup.DEFAULT)
        active = set()
        for row in rows:
            active.update(dedup.parse(row["dedup_parts"]))
        return list(dedup.normalize(active))

    def set_dedup_parts(self, username, values):
        """ذخیرهٔ بخش‌های شناسهٔ تکرار PASS؛ خروجی: (موفق؟, پیام فارسی)."""
        return self.update_user(username, dedup_parts=values)

    def log_event(self, username, action, actor="", detail=""):
        """یک رویداد حساب ثبت می‌کند (ورود/خروج/تغییر رمز/تغییر کاربر).

        هیچ‌وقت رمز یا هش ذخیره نمی‌شود؛ فقط نام کاربری، نوع رویداد، عامل و توضیح.
        """
        username = normalize_username(username) or (username or "").strip() or "(ناشناس)"
        with _connect(self.db_path) as conn:
            conn.execute("""INSERT INTO account_events(username, action, actor, detail, created_at)
                            VALUES(?,?,?,?,?)""",
                         (username, str(action), actor or "", detail or "",
                          datetime.now().strftime("%Y-%m-%dT%H:%M:%S")))
        return True

    def clear_events(self):
        """۱.۵۱.۰: پاک‌کردن کامل لاگ رویدادهای حساب (فقط برای ادمین)."""
        with _connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM account_events")
            return cur.rowcount

    def _event_clauses(self, username=None, search="", actions=None):
        clauses, params = [], []
        if username:
            clauses.append("LOWER(username) = LOWER(?)")
            params.append(username)
        if actions:
            clauses.append("action IN (%s)" % ",".join("?" * len(actions)))
            params.extend(actions)
        if search:
            like = f"%{search.strip()}%"
            clauses.append("(username LIKE ? OR actor LIKE ? OR action LIKE ? OR detail LIKE ? "
                           "OR created_at LIKE ?)")
            params.extend([like] * 5)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def list_events(self, limit=500, username=None, search="", actions=None, offset=0):
        """رویدادهای حساب، تازه‌ترین اول. limit=None/<=0 یعنی همهٔ رکوردها بدون سقف."""
        where, params = self._event_clauses(username=username, search=search, actions=actions)
        query = "SELECT * FROM account_events" + where + " ORDER BY id DESC"
        if limit is not None:
            lim = int(limit)
            if lim > 0:
                query += " LIMIT ?"
                params.append(lim)
                off = max(0, int(offset or 0))
                if off > 0:
                    query += " OFFSET ?"
                    params.append(off)
        with _connect(self.db_path) as conn:
            return [dict(row) for row in conn.execute(query, params)]

    def count_events(self, username=None, search="", actions=None):
        """تعداد دقیق کل رویدادهای حساب منطبق با فیلترها (بدون سقف)."""
        where, params = self._event_clauses(username=username, search=search, actions=actions)
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) c FROM account_events" + where, params).fetchone()
        return int(row["c"] or 0) if row else 0

    def action_counts(self, username=None):
        """شمارش دقیق رویدادها به تفکیک action روی کل جدول (بدون سقف)."""
        where, params = self._event_clauses(username=username)
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT action, COUNT(*) c FROM account_events" + where + " GROUP BY action",
                params).fetchall()
        return {str(row["action"] or ""): int(row["c"] or 0) for row in rows}

    def last_login(self, username):
        """زمان آخرین ورود موفق (رشتهٔ میلادی) یا رشتهٔ خالی."""
        with _connect(self.db_path) as conn:
            row = conn.execute("""SELECT created_at FROM account_events
                                  WHERE LOWER(username) = LOWER(?) AND action='login_ok'
                                  ORDER BY id DESC LIMIT 1""",
                               (normalize_username(username) or username,)).fetchone()
        return row["created_at"] if row else ""

    # -- ساخت و مدیریت ----------------------------------------------------
    def ensure_default_users(self):
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) c FROM users").fetchone()
            if row["c"] > 0:
                return
            for username, password, role in _DEFAULT_USERS:
                salt = secrets.token_hex(16)
                conn.execute(
                    "INSERT INTO users(username, role, salt, hash, code, permissions, "
                    "created_at) VALUES(?,?,?,?,?,?,?)",
                    (username, role, salt, _hash(password, salt), "",
                     perms.serialize(perms.defaults_for(role)),
                     datetime.now().isoformat(timespec="seconds")))

    def verify(self, username, password):
        """نقش کاربر را برمی‌گرداند ('admin'/'operator') یا None اگر رمز اشتباه باشد."""
        role, _reason = self.verify_debug(username, password)
        return role

    def verify_debug(self, username, password):
        """مانند verify ولی با دلیل دقیق شکست — برای عیب‌یابی (رمز هرگز برگردانده/ذخیره نمی‌شود)."""
        if not username or not password:
            return None, "empty_fields"
        try:
            with _connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT * FROM users WHERE LOWER(username)=LOWER(?)",
                    (username.strip(),)).fetchone()
        except Exception as exc:
            return None, f"db_error:{exc}"
        if row is None:
            return None, "no_such_user"
        try:
            expected = _hash(password, row["salt"])
        except Exception as exc:
            return None, f"hash_error:{exc}"
        if not secrets.compare_digest(expected, row["hash"]):
            return None, "wrong_password"
        return row["role"], "ok"

    def set_password(self, username, new_password):
        salt = secrets.token_hex(16)
        with _connect(self.db_path) as conn:
            cur = conn.execute(
                "UPDATE users SET salt=?, hash=? WHERE LOWER(username)=LOWER(?)",
                (salt, _hash(new_password, salt), normalize_username(username)))
        return cur.rowcount > 0

    def reset_default_users(self):
        """حذف همهٔ حساب‌ها و ساخت دوبارهٔ حساب‌های پیش‌فرض (admin/admin و operator/operator).
        فقط برای حالت «رمز ادمین فراموش شده»؛ تاریخچهٔ چاپ دست‌نخورده می‌ماند."""
        with _connect(self.db_path) as conn:
            conn.execute("DELETE FROM users")
        self.ensure_default_users()

    # -- خواندن ------------------------------------------------------------
    def list_users(self):
        """فهرست (نام کاربری، نقش) — برای سازگاری با کدهای قبلی."""
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT username, role FROM users ORDER BY role, username").fetchall()
        return [(r["username"], r["role"]) for r in rows]

    def list_users_detailed(self):
        """فهرست کامل برای صفحهٔ مدیریت کاربران (بدون salt و هش)."""
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT username, role, code, permissions, dedup_parts, "
                "dup_quota_daily, created_at "
                "FROM users ORDER BY role, username").fetchall()
        result = []
        for r in rows:
            item = {"username": r["username"], "role": r["role"],
                    "code": r["code"] or "",
                    "permissions": list(perms.parse(r["permissions"])),
                    "permissions_text": r["permissions"] or "",
                    "dedup_parts": list(dedup.parse(r["dedup_parts"])),
                    "dedup_parts_text": dedup.serialize(dedup.parse(r["dedup_parts"])),
                    "dedup_parts_set": r["dedup_parts"] is not None,
                    "dup_quota_daily": int(r["dup_quota_daily"] or 0),
                    "created_at": r["created_at"]}
            item["last_login"] = self.last_login(r["username"])
            result.append(item)
        return result

    def get_user(self, username):
        with _connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT username, role, code, permissions, dedup_parts, "
                "dup_quota_daily, created_at "
                "FROM users WHERE LOWER(username)=LOWER(?)",
                (normalize_username(username),)).fetchone()
        if row is None:
            return None
        return {"username": row["username"], "role": row["role"],
                "code": row["code"] or "",
                "permissions": list(perms.parse(row["permissions"])),
                "permissions_text": row["permissions"] or "",
                "dedup_parts": list(dedup.parse(row["dedup_parts"])),
                "dedup_parts_text": dedup.serialize(dedup.parse(row["dedup_parts"])),
                "dedup_parts_set": row["dedup_parts"] is not None,
                "dup_quota_daily": int(row["dup_quota_daily"] or 0),
                "created_at": row["created_at"]}

    def code_for(self, username):
        """کدِ چاپیِ کاربر (برای متغیر {user})؛ اگر کد نداشته باشد رشتهٔ خالی."""
        user = self.get_user(username)
        return (user or {}).get("code", "")

    def permissions_for(self, username):
        """مجوزهای مؤثر کاربر (admin = همه، operator = تیک‌خورده‌ها)."""
        user = self.get_user(username)
        if user is None:
            return frozenset()
        return perms.effective(user["role"], user["permissions_text"])

    def set_permissions(self, username, values):
        """ذخیرهٔ سطح دسترسی؛ خروجی: (موفق؟, پیام فارسی)."""
        return self.update_user(username, permissions=values)

    def count_admins(self):
        with _connect(self.db_path) as conn:
            return int(conn.execute(
                "SELECT COUNT(*) c FROM users WHERE role='admin'").fetchone()["c"])

    # -- نوشتن (مدیریت کاربران) --------------------------------------------
    def create_user(self, username, password, role, code="", permissions=None,
                    dedup_parts=None, dup_quota_daily=0):
        """ساخت کاربر جدید. خروجی: (موفق؟, پیام فارسی)."""
        username = normalize_username(username)
        problem = validate_username(username) or validate_password(password)
        if problem:
            return False, problem
        problem = validate_code(code)
        if problem:
            return False, problem
        if role not in _ROLES:
            return False, "نقش انتخاب‌شده معتبر نیست."
        if self.get_user(username) is not None:
            return False, "کاربری با این نام از قبل وجود دارد."
        bad = perms.unknown(permissions)
        if bad:
            return False, f"مجوز ناشناخته: {bad[0]}"
        allowed = perms.defaults_for(role) if permissions is None else perms.normalize(permissions)
        bad_parts = dedup.unknown(dedup_parts)
        if bad_parts:
            return False, f"بخش ناشناختهٔ شناسهٔ تکرار: {bad_parts[0]}"
        chosen_parts = dedup.DEFAULT if dedup_parts is None else dedup.normalize(dedup_parts)
        try:
            quota = parse_quota(dup_quota_daily)
        except ValueError as exc:
            return False, str(exc)
        quota = 0 if quota is None else quota

        salt = secrets.token_hex(16)
        try:
            with _connect(self.db_path) as conn:
                conn.execute(
                    "INSERT INTO users(username, role, salt, hash, code, permissions, "
                    "dedup_parts, dup_quota_daily, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (username, role, salt, _hash(password, salt), normalize_code(code),
                     perms.serialize(allowed), dedup.serialize(chosen_parts), quota,
                     datetime.now().isoformat(timespec="seconds")))
        except sqlite3.IntegrityError:
            return False, "کاربری با این نام از قبل وجود دارد."
        return True, "کاربر ساخته شد."

    def update_user(self, username, role=None, code=None, permissions=None,
                    dedup_parts=None, current_user=None, new_username=None,
                    dup_quota_daily=None):
        """ویرایش نام کاربری، نقش، کد، مجوزها و سهمیهٔ چاپ تکراری.

        خروجی: (موفق؟, پیام فارسی). مقدار ``dup_quota_daily=None`` یعنی دست نخوردن.
        """
        user = self.get_user(username)
        if user is None:
            return False, "کاربر پیدا نشد."

        target_username = user["username"]
        if new_username is not None:
            cleaned = str(new_username).strip()
            if cleaned and cleaned.lower() != user["username"].lower():
                if user["username"].lower() == "admin":
                    return False, "نام کاربری «admin» قابل تغییر نیست."
                u_err = validate_username(cleaned)
                if u_err:
                    return False, u_err
                if self.get_user(cleaned) is not None:
                    return False, "این نام کاربری قبلاً ثبت شده است."
                target_username = cleaned
            elif cleaned:
                target_username = cleaned

        new_role = user["role"] if role is None else role
        new_code = user["code"] if code is None else normalize_code(code)

        if new_role not in _ROLES:
            return False, "نقش انتخاب‌شده معتبر نیست."
        problem = validate_code(new_code)
        if problem:
            return False, problem
        if user["role"] == "admin" and new_role != "admin" and self.count_admins() <= 1:
            return False, "آخرین ادمین را نمی‌توان از نقش ادمین خارج کرد."

        if permissions is None:
            # اگر نقش عوض شده و سطح دسترسی دستی داده نشده، پیش‌فرض نقش جدید
            if new_role != user["role"]:
                new_permissions = perms.defaults_for(new_role)
            else:
                new_permissions = perms.parse(user["permissions_text"])
        else:
            bad = perms.unknown(permissions)
            if bad:
                return False, f"مجوز ناشناخته: {bad[0]}"
            new_permissions = perms.normalize(permissions)

        # ۱.۵۰.۰ (امنیت): هیچ‌کس غیر از خود ادمین اصلی (admin) — حتی مدیر جدید —
        # نمی‌تواند نقش یا سطح دسترسی حساب admin را تغییر دهد.
        if user["username"].lower() == "admin" and current_user:
            if str(current_user).strip().lower() != "admin":
                old_perms = perms.parse(user["permissions_text"])
                if new_role != user["role"] or set(new_permissions) != set(old_perms):
                    return False, "فقط خود ادمین اصلی (admin) می‌تواند نقش یا سطح دسترسی حساب admin را تغییر دهد."

        if dedup_parts is None:
            new_parts = None                     # دست نمی‌خورد
        else:
            bad_parts = dedup.unknown(dedup_parts)
            if bad_parts:
                return False, f"بخش ناشناختهٔ شناسهٔ تکرار: {bad_parts[0]}"
            new_parts = dedup.serialize(dedup_parts)     # '' هم مجاز است (خاموش)

        try:
            new_quota = parse_quota(dup_quota_daily)    # None = دست نمی‌خورد
        except ValueError as exc:
            return False, str(exc)

        sets = ["username=?", "role=?", "code=?", "permissions=?"]
        args = [target_username, new_role, new_code, perms.serialize(new_permissions)]
        if new_parts is not None:
            sets.append("dedup_parts=?")
            args.append(new_parts)
        if new_quota is not None:
            sets.append("dup_quota_daily=?")
            args.append(new_quota)
        args.append(user["username"])
        with _connect(self.db_path) as conn:
            conn.execute(
                f"UPDATE users SET {', '.join(sets)} WHERE username=? COLLATE NOCASE",
                args)
        return True, "تغییرات ذخیره شد."

    def set_code(self, username, code):
        ok, _msg = self.update_user(username, code=code)
        return ok

    def delete_user(self, username, current_user=None):
        """حذف کاربر. خروجی: (موفق؟, پیام فارسی)."""
        user = self.get_user(username)
        if user is None:
            return False, "کاربر پیدا نشد."
        if current_user and user["username"].lower() == normalize_username(current_user).lower():
            return False, "حساب خودتان را نمی‌توانید حذف کنید."
        if user["role"] == "admin" and self.count_admins() <= 1:
            return False, "آخرین ادمین را نمی‌توان حذف کرد."

        with _connect(self.db_path) as conn:
            conn.execute("DELETE FROM users WHERE LOWER(username)=LOWER(?)", (user["username"],))
        return True, "کاربر حذف شد."
