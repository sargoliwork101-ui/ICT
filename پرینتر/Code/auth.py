# -------------------------------------------------------------------
# Project: ICT Printer
# Module: احراز هویت — کاربران، نقش‌ها (admin|operator)، رمزهای هش‌شده
# Version: 1.2.1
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
        if not username or not password:
            return None
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE username=?",
                               (username.strip(),)).fetchone()
        if row is None:
            return None
        expected = _hash(password, row["salt"])
        if not secrets.compare_digest(expected, row["hash"]):
            return None
        return row["role"]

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
