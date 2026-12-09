# -------------------------------------------------------------------
# Project: ICT Printer
# Module: احراز هویت — کاربران، نقش‌ها (admin|operator)، رمزهای هش‌شده
# Version: 1.28.3
# -------------------------------------------------------------------

import hashlib
import os
import secrets
import sqlite3
from datetime import datetime

_ITERATIONS = 200_000
_ROLES = ("admin", "operator")

_DEFAULT_USERS = [
    ("admin", "admin", "admin"),        # هشدار: پیش‌فرض است؛ باید در اولین ورود عوض شود
    ("operator", "operator", "operator"),
]


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt_hex), _ITERATIONS).hex()


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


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


class UserStore:
    """مدیریت کاربران در همان دیتابیس SQLite برنامه (کاملاً آفلاین)."""

    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with _connect(db_path) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS users(
                username TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK(role IN ('admin','operator')),
                salt TEXT NOT NULL,
                hash TEXT NOT NULL,
                created_at TEXT NOT NULL)""")
        self.ensure_default_users()

    def ensure_default_users(self):
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) c FROM users").fetchone()
            if row["c"] > 0:
                return
            for username, password, role in _DEFAULT_USERS:
                salt = secrets.token_hex(16)
                conn.execute(
                    "INSERT INTO users(username, role, salt, hash, created_at) VALUES(?,?,?,?,?)",
                    (username, role, salt, _hash(password, salt),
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
                    "SELECT * FROM users WHERE username=? COLLATE NOCASE",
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
                "UPDATE users SET salt=?, hash=? WHERE username=?",
                (salt, _hash(new_password, salt), username))
        return cur.rowcount > 0

    def reset_default_users(self):
        """حذف همهٔ حساب‌ها و ساخت دوبارهٔ حساب‌های پیش‌فرض (admin/admin و operator/operator).
        فقط برای حالت «رمز ادمین فراموش شده»؛ تاریخچهٔ چاپ دست‌نخورده می‌ماند."""
        with _connect(self.db_path) as conn:
            conn.execute("DELETE FROM users")
        self.ensure_default_users()

    def list_users(self):
        with _connect(self.db_path) as conn:
            rows = conn.execute("SELECT username, role FROM users ORDER BY role, username").fetchall()
        return [(r["username"], r["role"]) for r in rows]
