# -*- coding: utf-8 -*-
"""
تست منطق احراز هویت — auth_store.py (بدون Flask و بدون مرورگر)
اجرا: python -m unittest Tester.test_auth -v

پوشش: ساخت حساب‌های پیش‌فرض، هش رمز، مقایسهٔ امن، تغییر رمز، Migration جدول
قدیمی، محدودکنندهٔ تلاش ناموفق و لاگ ممیزی بدون رمز.
"""
import os
import sqlite3
import sys
import tempfile
import unittest

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(TESTER_DIR, "..", "Code"))

from auth_store import (  # noqa: E402
    LoginThrottle,
    UserStore,
    auth_log_path,
    hash_password,
)


def make_store():
    tmp = tempfile.mkdtemp(prefix="ict_auth_test_")
    db_path = os.path.join(tmp, "ict_data.db")
    return UserStore(db_path), db_path, tmp


class TestDefaultAccounts(unittest.TestCase):
    def setUp(self):
        self.store, self.db_path, self.tmp = make_store()

    def test_defaults_created_on_first_run(self):
        self.assertEqual(self.store.count_users(), 2)
        self.assertTrue(self.store.created_default_accounts)
        roles = {user["username"]: user["role"] for user in self.store.list_users()}
        self.assertEqual(roles, {"admin": "admin", "operator": "operator"})

    def test_defaults_require_password_change(self):
        user = self.store.verify("admin", "admin")
        self.assertIsNotNone(user)
        self.assertTrue(user.must_change)

    def test_defaults_not_recreated_on_second_open(self):
        again = UserStore(self.db_path)
        self.assertEqual(again.count_users(), 2)
        self.assertFalse(again.created_default_accounts)


class TestPasswordHandling(unittest.TestCase):
    def setUp(self):
        self.store, self.db_path, self.tmp = make_store()

    def test_correct_credentials(self):
        user = self.store.verify("admin", "admin")
        self.assertEqual(user.username, "admin")
        self.assertEqual(user.role, "admin")
        self.assertTrue(user.is_admin)

    def test_username_is_case_insensitive(self):
        self.assertIsNotNone(self.store.verify("ADMIN", "admin"))
        self.assertIsNotNone(self.store.verify("  Admin ", "admin"))

    def test_wrong_password_rejected_with_reason(self):
        user, reason = self.store.verify_debug("admin", "wrong")
        self.assertIsNone(user)
        self.assertEqual(reason, "wrong_password")

    def test_unknown_user_rejected_with_reason(self):
        user, reason = self.store.verify_debug("ghost", "whatever")
        self.assertIsNone(user)
        self.assertEqual(reason, "no_such_user")

    def test_empty_fields_rejected(self):
        self.assertEqual(self.store.verify_debug("", "x")[1], "empty_fields")
        self.assertEqual(self.store.verify_debug("admin", "")[1], "empty_fields")

    def test_password_never_stored_in_plaintext(self):
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT username, password_hash, salt FROM users").fetchall()
        for username, password_hash, salt in rows:
            self.assertNotIn(username, password_hash)
            self.assertEqual(len(salt), 32)          # hex 16 بایت
            self.assertEqual(len(password_hash), 64)  # sha256 hex
        # ستون متن ساده‌ای برای رمز وجود ندارد و مقدار ذخیره‌شده همان هش است.
        with sqlite3.connect(self.db_path) as conn:
            stored = conn.execute(
                "SELECT password_hash FROM users WHERE username='admin'"
            ).fetchone()[0]
        self.assertNotEqual(stored, "admin")
        self.assertEqual(len(stored), 64)

    def test_salt_is_unique_per_user(self):
        with sqlite3.connect(self.db_path) as conn:
            salts = [row[0] for row in conn.execute("SELECT salt FROM users")]
        self.assertEqual(len(salts), len(set(salts)))

    def test_hash_function_is_deterministic(self):
        salt = "ab" * 16
        self.assertEqual(hash_password("secret", salt), hash_password("secret", salt))
        self.assertNotEqual(hash_password("secret", salt), hash_password("secret2", salt))

    def test_set_password_changes_login_and_clears_must_change(self):
        self.assertTrue(self.store.set_password("admin", "NewSecret123"))
        self.assertIsNone(self.store.verify("admin", "admin"))
        user = self.store.verify("admin", "NewSecret123")
        self.assertIsNotNone(user)
        self.assertFalse(user.must_change)

    def test_set_password_for_missing_user_returns_false(self):
        self.assertFalse(self.store.set_password("nobody", "whatever123"))

    def test_create_user_validation(self):
        self.assertTrue(self.store.create_user("qa1", "Password123", "operator"))
        self.assertFalse(self.store.create_user("qa1", "Password123", "operator"))
        with self.assertRaises(ValueError):
            self.store.create_user("qa2", "Password123", "root")

    def test_reset_default_users_restores_access(self):
        self.store.set_password("admin", "Changed123")
        self.assertEqual(self.store.reset_default_users(), 2)
        user = self.store.verify("admin", "admin")
        self.assertIsNotNone(user)
        self.assertTrue(user.must_change)

    def test_list_users_never_exposes_hashes(self):
        users = self.store.list_users()
        self.assertTrue(users)
        for entry in users:
            self.assertNotIn("password_hash", entry)
            self.assertNotIn("salt", entry)


class TestLegacyMigration(unittest.TestCase):
    def test_old_users_table_is_migrated(self):
        tmp = tempfile.mkdtemp(prefix="ict_auth_legacy_")
        db_path = os.path.join(tmp, "ict_data.db")
        salt = "cd" * 16
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "CREATE TABLE users (username TEXT PRIMARY KEY, role TEXT NOT NULL, "
                "salt TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO users VALUES (?,?,?,?,?)",
                ("legacy", "admin", salt, hash_password("LegacyPass1", salt), "2026-01-01"),
            )
            conn.commit()

        store = UserStore(db_path)
        user = store.verify("legacy", "LegacyPass1")
        self.assertIsNotNone(user, "کاربر جدول قدیمی باید بعد از Migration کار کند")
        self.assertEqual(user.role, "admin")

        columns = {row[1] for row in sqlite3.connect(db_path).execute("PRAGMA table_info(users)")}
        for expected in ("password_hash", "iterations", "must_change", "updated_at"):
            self.assertIn(expected, columns)


class TestLoginThrottle(unittest.TestCase):
    def test_locks_after_max_attempts(self):
        now = [1000.0]
        throttle = LoginThrottle(max_attempts=3, lock_seconds=30, clock=lambda: now[0])
        self.assertEqual(throttle.lock_remaining("bob"), 0.0)
        self.assertEqual(throttle.register_failure("bob"), 0.0)
        self.assertEqual(throttle.register_failure("bob"), 0.0)
        self.assertEqual(throttle.register_failure("bob"), 30.0)
        self.assertGreater(throttle.lock_remaining("bob"), 0.0)

    def test_lock_expires(self):
        now = [1000.0]
        throttle = LoginThrottle(max_attempts=2, lock_seconds=30, clock=lambda: now[0])
        throttle.register_failure("bob")
        throttle.register_failure("bob")
        now[0] += 31
        self.assertEqual(throttle.lock_remaining("bob"), 0.0)

    def test_reset_clears_failures(self):
        now = [1000.0]
        throttle = LoginThrottle(max_attempts=2, lock_seconds=30, clock=lambda: now[0])
        throttle.register_failure("bob")
        throttle.reset("bob")
        self.assertEqual(throttle.register_failure("bob"), 0.0)

    def test_username_key_is_case_insensitive(self):
        now = [1000.0]
        throttle = LoginThrottle(max_attempts=2, lock_seconds=30, clock=lambda: now[0])
        throttle.register_failure("Bob")
        throttle.register_failure("bob")
        self.assertGreater(throttle.lock_remaining("BOB"), 0.0)


class TestAuditLog(unittest.TestCase):
    def setUp(self):
        self.store, self.db_path, self.tmp = make_store()

    def test_failed_login_is_logged_without_password(self):
        from auth_store import write_audit
        user, reason = self.store.verify_debug("admin", "SuperSecret!")
        self.assertIsNone(user)
        write_audit(self.db_path, "login_failed", "admin", reason)
        log = open(auth_log_path(self.db_path), encoding="utf-8").read()
        self.assertIn("login_failed", log)
        self.assertIn("wrong_password", log)
        self.assertNotIn("SuperSecret!", log)

    def test_audit_line_has_no_newline_injection(self):
        from auth_store import write_audit
        write_audit(self.db_path, "test", "bad\nname", "detail\nnext")
        lines = open(auth_log_path(self.db_path), encoding="utf-8").read().splitlines()
        self.assertTrue(all("event=" in line for line in lines))


class TestResetTool(unittest.TestCase):
    """ابزار بازیابی رمز (Code/reset_users.py) — بدون تعامل و بدون اثر روی دیتابیس واقعی."""

    def test_backup_and_self_check(self):
        from pathlib import Path
        import reset_users

        store, db_path, _tmp = make_store()
        store.set_password("admin", "ChangedPass1")
        self.assertFalse(reset_users.self_check(Path(db_path)))

        backup = reset_users.backup_database(Path(db_path))
        self.assertTrue(backup.is_file())
        self.assertIn(".bak-reset-", backup.name)

        store.reset_default_users()
        self.assertTrue(reset_users.self_check(Path(db_path)))

    def test_default_db_path_is_under_appdata(self):
        import reset_users
        path = reset_users.default_db_path()
        self.assertEqual(path.name, "ict_data.db")
        self.assertEqual(path.parent.name, "ICTAnalyzerPro")


if __name__ == "__main__":
    unittest.main(verbosity=2)
