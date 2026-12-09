# -------------------------------------------------------------------
# Project: ICT Analyzer Pro
# Module: auth_store — کاربران، نقش‌ها و رمزهای هش‌شده (بدون وابستگی به Flask)
# Version: 27.23
# -------------------------------------------------------------------
"""منطق خالص احراز هویت در همان دیتابیس SQLite برنامه.

این ماژول هیچ وابستگی به Flask ندارد تا جداگانه و بدون سرور تست شود
(قانون ۴: جداسازی منطق خالص از لایهٔ وب).

نکات امنیتی (قانون ۶):
- رمزها هرگز به‌صورت متن ساده ذخیره نمی‌شوند؛ PBKDF2-HMAC-SHA256 با salt تصادفی.
- مقایسهٔ هش با ``secrets.compare_digest`` (مقاوم به حملهٔ زمان‌سنجی).
- رمز هرگز در لاگ نوشته نمی‌شود؛ فقط نام کاربری و دلیل شکست.
- نام کاربری با COLLATE NOCASE مقایسه می‌شود (تایپ Admin هم کار می‌کند).
"""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable, Optional

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 200_000
SALT_BYTES = 16
ROLES = ("admin", "operator")

# حساب‌های پیش‌فرضِ اولین اجرا — طبق درخواست صاحب پروژه، بعد از اولین ورود
# باید رمز عوض شود (پرچم must_change).
DEFAULT_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("admin", "admin", "admin"),
    ("operator", "operator", "operator"),
)

# طول‌های مجاز ورودی؛ از هش‌کردن ورودی غول‌پیکر (DoS) جلوگیری می‌کند.
MAX_USERNAME_LENGTH = 64
MAX_PASSWORD_LENGTH = 512

AUTH_LOG_FILENAME = "auth_debug.log"
AUTH_LOG_MAX_BYTES = 512 * 1024

_USERS_DDL = """
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY COLLATE NOCASE,
    role          TEXT NOT NULL,
    salt          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    iterations    INTEGER NOT NULL DEFAULT 200000,
    must_change   INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
)
"""

# ستون‌هایی که در نسخه‌های قدیمی جدول نبوده‌اند (Migration امن، بدون پاک‌کردن داده).
_USERS_COLUMNS = {
    "role": "TEXT NOT NULL DEFAULT 'operator'",
    "salt": "TEXT NOT NULL DEFAULT ''",
    "password_hash": "TEXT NOT NULL DEFAULT ''",
    "iterations": "INTEGER NOT NULL DEFAULT 200000",
    "must_change": "INTEGER NOT NULL DEFAULT 0",
    "created_at": "TEXT NOT NULL DEFAULT ''",
    "updated_at": "TEXT NOT NULL DEFAULT ''",
}

_DUMMY_SALT = "00" * SALT_BYTES


@dataclass(frozen=True)
class User:
    """کاربر تأییدشده — همان چیزی که در نشست ذخیره می‌شود."""

    username: str
    role: str
    must_change: bool = False

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def _normalize_username(username: str) -> str:
    return (username or "").strip()


def hash_password(password: str, salt_hex: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """هش PBKDF2-HMAC-SHA256 رمز با salt داده‌شده."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        iterations,
    ).hex()


def _new_salt() -> str:
    return secrets.token_hex(SALT_BYTES)


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def _connection(db_path: str):
    conn = _connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# لاگ عیب‌یابی/ممیزی (رمز هرگز نوشته نمی‌شود)
# ---------------------------------------------------------------------------

def auth_log_path(db_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(db_path)), AUTH_LOG_FILENAME)


def _rotate_log_if_needed(log_path: str) -> None:
    try:
        if os.path.getsize(log_path) > AUTH_LOG_MAX_BYTES:
            os.replace(log_path, log_path + ".old")
    except OSError:
        pass


def write_audit(db_path: str, event: str, username: str = "", detail: str = "") -> None:
    """ثبت یک رویداد ورود در ``auth_debug.log`` — هرگز رمز عبور را ذخیره نمی‌کند."""
    log_path = auth_log_path(db_path)
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        _rotate_log_if_needed(log_path)
        safe_user = _normalize_username(username).replace("\n", " ")[:MAX_USERNAME_LENGTH]
        safe_detail = (detail or "").replace("\n", " ")[:200]
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"{_now_iso()} event={event} username={safe_user!r} detail={safe_detail}\n")
    except OSError as exc:  # لاگ نباید مسیر ورود را بشکند
        logger.warning("نوشتن لاگ احراز هویت ممکن نشد: %s", exc)


# ---------------------------------------------------------------------------
# محدودکنندهٔ تلاش ناموفق (ضد حملهٔ حدس رمز)
# ---------------------------------------------------------------------------

class LoginThrottle:
    """قفل موقت پس از چند تلاش ناموفق برای یک نام کاربری.

    کاملاً در حافظه و thread-safe است؛ برای ساعت در تست‌ها می‌توان ``clock`` داد.
    """

    def __init__(
        self,
        max_attempts: int = 5,
        lock_seconds: int = 60,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 500,
    ):
        self._max = max(1, int(max_attempts))
        self._lock_seconds = max(1, int(lock_seconds))
        self._clock = clock
        self._max_keys = max(10, int(max_keys))
        # شکست‌های قدیمی‌تر از این پنجره نادیده گرفته می‌شوند (تا قفل برای همیشه نماند).
        self._window = max(300.0, self._lock_seconds * 10.0)
        self._state: dict[str, dict[str, float]] = {}
        self._mutex = threading.Lock()

    @staticmethod
    def key_for(username: str) -> str:
        return _normalize_username(username).casefold()

    def lock_remaining(self, username: str) -> float:
        """ثانیه‌های باقی‌ماندهٔ قفل؛ صفر یعنی اجازهٔ تلاش هست."""
        key = self.key_for(username)
        with self._mutex:
            entry = self._state.get(key)
            if not entry:
                return 0.0
            now = self._clock()
            until = entry.get("until", 0.0)
            if until > now:
                return until - now
            if until:
                # قفل تمام شده است؛ شمارنده هم پاک می‌شود.
                self._state.pop(key, None)
                return 0.0
            if now - entry.get("last", now) > self._window:
                self._state.pop(key, None)
            return 0.0

    def register_failure(self, username: str) -> float:
        """یک شکست ثبت می‌کند؛ اگر به سقف رسید، ثانیه‌های قفل را برمی‌گرداند."""
        key = self.key_for(username)
        with self._mutex:
            self._prune_locked()
            entry = self._state.setdefault(key, {"fails": 0.0, "until": 0.0})
            now = self._clock()
            if entry["until"] and now >= entry["until"]:
                entry["fails"] = 0.0
                entry["until"] = 0.0
            entry["fails"] += 1
            entry["last"] = now
            if entry["fails"] >= self._max:
                entry["fails"] = 0.0
                entry["until"] = now + self._lock_seconds
                return float(self._lock_seconds)
            return 0.0

    def reset(self, username: str) -> None:
        with self._mutex:
            self._state.pop(self.key_for(username), None)

    def _prune_locked(self) -> None:
        if len(self._state) <= self._max_keys:
            return
        now = self._clock()
        for key in [k for k, v in self._state.items() if v.get("until", 0.0) <= now]:
            self._state.pop(key, None)


# ---------------------------------------------------------------------------
# انبار کاربران
# ---------------------------------------------------------------------------

class UserStore:
    """مدیریت کاربران در همان دیتابیس SQLite برنامه (کاملاً آفلاین)."""

    def __init__(self, db_path: str):
        self.db_path = os.fspath(db_path)
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        # اگر در همین اجرا حساب‌های پیش‌فرض ساخته شدند، صفحهٔ ورود راهنمای اولین اجرا را نشان می‌دهد.
        self.created_default_accounts = False
        self._init_schema()
        self.ensure_default_users()

    # -- ساخت جدول و Migration امن -----------------------------------------
    def _init_schema(self) -> None:
        with _connection(self.db_path) as conn:
            conn.execute(_USERS_DDL)
            existing = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
            added = set()
            for column, column_type in _USERS_COLUMNS.items():
                if column not in existing:
                    # نام ستون‌ها ثابت و از کد است؛ ورودی کاربر نیست (SQL پارامتری لازم ندارد).
                    conn.execute(f"ALTER TABLE users ADD COLUMN {column} {column_type}")
                    added.add(column)
            # سازگاری با جدول قدیمیِ Printer که ستونش «hash» بود.
            if "password_hash" in added and "hash" in existing:
                conn.execute("UPDATE users SET password_hash = hash WHERE password_hash = ''")
            conn.commit()

    def ensure_default_users(self) -> bool:
        """اگر جدول کاربران خالی است، حساب‌های پیش‌فرض را می‌سازد."""
        with self._lock, _connection(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            if count:
                return False
            for username, password, role in DEFAULT_ACCOUNTS:
                self._insert_user(conn, username, password, role, must_change=True)
            conn.commit()
            self.created_default_accounts = True
        write_audit(self.db_path, "bootstrap_default_users", detail="admin,operator")
        return True

    def _insert_user(self, conn, username, password, role, must_change: bool) -> None:
        salt = _new_salt()
        now = _now_iso()
        conn.execute(
            """INSERT INTO users
               (username, role, salt, password_hash, iterations, must_change, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                _normalize_username(username),
                role,
                salt,
                hash_password(password, salt),
                PBKDF2_ITERATIONS,
                1 if must_change else 0,
                now,
                now,
            ),
        )

    # -- احراز هویت ---------------------------------------------------------
    def verify(self, username: str, password: str) -> Optional[User]:
        """کاربر تأییدشده یا None."""
        user, _reason = self.verify_debug(username, password)
        return user

    def verify_debug(self, username: str, password: str) -> tuple[Optional[User], str]:
        """مانند verify ولی با دلیل دقیق شکست (برای لاگ عیب‌یابی)."""
        username = _normalize_username(username)
        if not username or not password:
            return None, "empty_fields"
        if len(username) > MAX_USERNAME_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
            return None, "input_too_long"
        try:
            with _connection(self.db_path) as conn:
                row = conn.execute(
                    "SELECT * FROM users WHERE username = ?", (username,)
                ).fetchone()
        except sqlite3.Error as exc:
            return None, f"db_error:{exc}"

        if row is None:
            # هش ساختگی محاسبه می‌شود تا زمان پاسخ برای «کاربر ناموجود» و «رمز غلط» یکسان بماند.
            hash_password(password, _DUMMY_SALT)
            return None, "no_such_user"

        try:
            expected = hash_password(password, row["salt"], int(row["iterations"] or PBKDF2_ITERATIONS))
        except (ValueError, TypeError) as exc:
            return None, f"hash_error:{exc}"

        if not secrets.compare_digest(expected, row["password_hash"]):
            return None, "wrong_password"

        return User(
            username=row["username"],
            role=row["role"],
            must_change=bool(row["must_change"]),
        ), "ok"

    # -- مدیریت رمز و کاربران ----------------------------------------------
    def set_password(self, username: str, new_password: str, must_change: bool = False) -> bool:
        """رمز کاربر را عوض می‌کند؛ True اگر کاربر وجود داشته باشد."""
        username = _normalize_username(username)
        if not username or not new_password:
            return False
        salt = _new_salt()
        with self._lock, _connection(self.db_path) as conn:
            cursor = conn.execute(
                """UPDATE users
                   SET salt = ?, password_hash = ?, iterations = ?, must_change = ?, updated_at = ?
                   WHERE username = ?""",
                (
                    salt,
                    hash_password(new_password, salt),
                    PBKDF2_ITERATIONS,
                    1 if must_change else 0,
                    _now_iso(),
                    username,
                ),
            )
            conn.commit()
            updated = cursor.rowcount > 0
        if updated:
            write_audit(self.db_path, "password_changed", username)
        return updated

    def create_user(self, username: str, password: str, role: str, must_change: bool = True) -> bool:
        username = _normalize_username(username)
        if not username or len(username) > MAX_USERNAME_LENGTH:
            return False
        if role not in ROLES:
            raise ValueError(f"نقش نامعتبر: {role}")
        if not password or len(password) > MAX_PASSWORD_LENGTH:
            return False
        with self._lock, _connection(self.db_path) as conn:
            try:
                self._insert_user(conn, username, password, role, must_change)
                conn.commit()
            except sqlite3.IntegrityError:
                return False
        write_audit(self.db_path, "user_created", username, detail=f"role={role}")
        return True

    def list_users(self) -> list[dict]:
        with _connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT username, role, must_change, created_at, updated_at FROM users ORDER BY role, username"
            ).fetchall()
        return [dict(row) for row in rows]

    def count_users(self) -> int:
        with _connection(self.db_path) as conn:
            return int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])

    def reset_default_users(self, accounts: Optional[Iterable[tuple[str, str, str]]] = None) -> int:
        """پاک‌کردن جدول کاربران و ساخت دوبارهٔ حساب‌های پیش‌فرض.

        برای حالت «رمز ادمین فراموش شده» است؛ داده‌های گزارش‌ها دست‌نخورده می‌مانند.
        """
        with self._lock, _connection(self.db_path) as conn:
            conn.execute("DELETE FROM users")
            for username, password, role in (accounts or DEFAULT_ACCOUNTS):
                self._insert_user(conn, username, password, role, must_change=True)
            conn.commit()
        write_audit(self.db_path, "reset_default_users", detail="accounts reset")
        return self.count_users()
