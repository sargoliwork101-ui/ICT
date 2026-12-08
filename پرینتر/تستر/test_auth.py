# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

from auth import UserStore


class TestUserStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_auth_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = UserStore(self.db)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_users_created(self):
        names = dict(self.users.list_users())
        self.assertEqual(names.get("admin"), "admin")
        self.assertEqual(names.get("operator"), "operator")

    def test_defaults_not_duplicated_on_reopen(self):
        again = UserStore(self.db)
        self.assertEqual(len(again.list_users()), 2)

    def test_verify_correct_and_wrong(self):
        self.assertEqual(self.users.verify("admin", "admin"), "admin")
        self.assertEqual(self.users.verify("operator", "operator"), "operator")
        self.assertIsNone(self.users.verify("admin", "wrong"))
        self.assertIsNone(self.users.verify("nobody", "whatever"))
        self.assertIsNone(self.users.verify("", ""))

    def test_change_password_roundtrip(self):
        self.assertTrue(self.users.set_password("admin", "s3cret!"))
        self.assertIsNone(self.users.verify("admin", "admin"))
        self.assertEqual(self.users.verify("admin", "s3cret!"), "admin")

    def test_verify_debug_reasons(self):
        role, reason = self.users.verify_debug("admin", "admin")
        self.assertEqual((role, reason), ("admin", "ok"))
        role, reason = self.users.verify_debug("Admin", "admin")   # case-insensitive
        self.assertEqual((role, reason), ("admin", "ok"))
        _, reason = self.users.verify_debug("nobody", "x")
        self.assertEqual(reason, "no_such_user")
        _, reason = self.users.verify_debug("admin", "WRONG")
        self.assertEqual(reason, "wrong_password")
        _, reason = self.users.verify_debug("", "")
        self.assertEqual(reason, "empty_fields")

    def test_reset_default_users_restores_access(self):
        # کاربر رمز ادمین را عوض می‌کند؛ بعد با «فراموشی رمز» کارت بازنشانی می‌شود
        self.assertTrue(self.users.set_password("admin", "newpass99"))
        self.assertIsNone(self.users.verify("admin", "admin"))
        self.users.reset_default_users()
        self.assertEqual(self.users.verify("admin", "admin"), "admin")
        self.assertEqual(self.users.verify("operator", "operator"), "operator")

    def test_user_store_public_api_complete(self):
        # محافظ در برابر جابه‌جایی آرایش متدها هنگام ویرایش فایل
        from auth import UserStore as US
        for method in ("ensure_default_users", "verify", "verify_debug",
                       "set_password", "reset_default_users", "list_users"):
            self.assertTrue(callable(getattr(US, method, None)),
                            f"UserStore.{method} پیدا نشد")

    def test_passwords_stored_hashed(self):
        import sqlite3
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT username, salt, hash FROM users").fetchall()
        conn.close()
        for username, salt, hash_ in rows:
            self.assertNotIn("admin", hash_)
            self.assertEqual(len(salt), 32)
            self.assertEqual(len(hash_), 64)


if __name__ == "__main__":
    unittest.main()
