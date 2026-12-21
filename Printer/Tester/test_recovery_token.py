# -*- coding: utf-8 -*-
"""بازیابی رمز ادمین — توکن و فراخوانی CLI (بازبینی ۲۰۲۶-۱۲-۱۳).

باگ اصلاح‌شده: recovery_token.py متد `reset_users_to_defaults` را صدا می‌زد
که در UserStore وجود نداشت (نام واقعی: `reset_default_users`).
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import auth           # noqa: E402
import recovery_token  # noqa: E402


class TestRecoveryToken(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "admin_recovery.token")

    def tearDown(self):
        self.tmp.cleanup()

    def test_ensure_verify_rotate_roundtrip(self):
        token = recovery_token.ensure_token(self.path)
        self.assertTrue(recovery_token.verify_token(token, self.path))
        self.assertFalse(recovery_token.verify_token("ICT-wrong", self.path))
        rotated = recovery_token.rotate_token(self.path)
        self.assertNotEqual(token, rotated)
        self.assertTrue(recovery_token.verify_token(rotated, self.path))
        self.assertFalse(recovery_token.verify_token(token, self.path))

    def test_cli_uses_existing_userstore_method(self):
        src = open(os.path.join(HERE, "..", "Code", "recovery_token.py"),
                   encoding="utf-8").read()
        self.assertNotIn("reset_users_to_defaults", src)
        self.assertIn("reset_default_users", src)
        self.assertTrue(hasattr(auth.UserStore, "reset_default_users"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
