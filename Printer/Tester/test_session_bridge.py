# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل نشست (ورود/خروج/تغییر رمز/بازیابی) — بدون tkinter و بدون webview
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `session_bridge.py` نوشته شدند.

قرارداد: صفحهٔ ورودِ HTML باید **همان** منطق پنجرهٔ Tk (`login.py`) را صدا بزند:
`auth.UserStore.verify_debug` · `auth.remembered_username` · `auth.remember_username` ·
`auth.log_login_failure` · `store.log_event` · `store.set_password` · `store.reset_default_users`.
هیچ رمزی نباید جایی ذخیره یا لاگ شود (قانون ۶).
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import auth            # noqa: E402
import config          # noqa: E402
import recovery_token  # noqa: E402
import session_bridge  # noqa: E402
import storage         # noqa: E402


class SessionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "session.db")
        self.history = storage.PrintHistory(self.db)      # جدول‌های kv/events مثل برنامهٔ واقعی
        self.store = auth.UserStore(self.db)
        self.bridge = session_bridge.SessionBridge(self.db, self.store)

    def tearDown(self):
        self.tmp.cleanup()


class TestStatus(SessionBase):
    def test_status_reports_login_requirement_and_remembered_user(self):
        data = self.bridge.status()
        self.assertTrue(data["ok"])
        self.assertEqual(data["login_required"], bool(config.LOGIN_REQUIRED))
        self.assertEqual(data["remembered"], "")
        self.assertEqual(data["version"], config.APP_VERSION)
        self.assertEqual(data["app_name"], config.APP_NAME)
        self.assertEqual(data["db_path"], self.db)

    def test_status_is_json_safe(self):
        json.dumps(self.bridge.status(), ensure_ascii=False)

    def test_login_can_be_switched_off_for_tests(self):
        bridge = session_bridge.SessionBridge(self.db, self.store, login_required=False)
        self.assertFalse(bridge.status()["login_required"])


class TestLogin(SessionBase):
    def test_correct_password_returns_profile(self):
        result = self.bridge.login("admin", "admin")
        self.assertTrue(result["ok"], result.get("message"))
        user = result["user"]
        self.assertEqual(user["username"], "admin")
        self.assertEqual(user["role"], "admin")
        self.assertEqual(sorted(user["permissions"]), sorted(auth.perms.KEYS))
        self.assertIn("code", user)
        self.assertIn("dedup_parts", user)

    def test_wrong_password_is_refused_and_logged(self):
        result = self.bridge.login("admin", "nope")
        self.assertFalse(result["ok"])
        self.assertNotIn("user", result)
        self.assertTrue(result["message"])
        events = self.store.list_events(limit=20)
        self.assertTrue(any(e["action"] == "login_fail" and e["username"] == "admin"
                            for e in events))

    def test_unknown_user_is_refused(self):
        result = self.bridge.login("ghost", "x")
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "no_such_user")

    def test_empty_fields_are_refused(self):
        self.assertFalse(self.bridge.login("", "")["ok"])
        self.assertFalse(self.bridge.login("admin", "")["ok"])

    def test_login_remembers_username_only(self):
        self.store.create_user("nina", "s3cret!", "operator")
        self.bridge.login("nina", "s3cret!")
        self.assertEqual(auth.remembered_username(self.db), "nina")
        self.assertEqual(self.bridge.status()["remembered"], "nina")
        # رمز هرگز نباید جایی در دیتابیس ذخیره شود (قانون ۶)
        with open(self.db, "rb") as fh:
            self.assertNotIn(b"s3cret!", fh.read())

    def test_previous_login_is_reported(self):
        first = self.bridge.login("admin", "admin")
        self.assertEqual(first["user"]["last_login"], "")
        second = self.bridge.login("admin", "admin")
        self.assertTrue(second["user"]["last_login"], "ورود قبلی باید گزارش شود")
        self.assertTrue(second["user"]["last_login_text"])

    def test_operator_permissions_are_effective_for_role(self):
        result = self.bridge.login("operator", "operator")
        self.assertTrue(result["ok"])
        self.assertEqual(sorted(result["user"]["permissions"]),
                         sorted(auth.perms.DEFAULT_OPERATOR))

    def test_login_is_logged(self):
        self.bridge.login("admin", "admin")
        events = self.store.list_events(limit=20)
        self.assertTrue(any(e["action"] == "login_ok" and e["username"] == "admin"
                            for e in events))

    def test_username_is_normalized(self):
        result = self.bridge.login("  admin  ", "admin")
        self.assertTrue(result["ok"])
        self.assertEqual(result["user"]["username"], "admin")


class TestLogout(SessionBase):
    def test_logout_is_logged(self):
        self.bridge.login("admin", "admin")
        result = self.bridge.logout("admin")
        self.assertTrue(result["ok"])
        events = self.store.list_events(limit=20)
        self.assertTrue(any(e["action"] == "logout" and e["username"] == "admin"
                            for e in events))


class TestOwnPassword(SessionBase):
    def test_change_requires_correct_old_password(self):
        result = self.bridge.change_own_password("operator", "wrong", "newpass", "newpass")
        self.assertFalse(result["ok"])
        self.assertIn("فعلی", result["message"])
        self.assertEqual(self.store.verify("operator", "operator"), "operator")

    def test_change_with_old_password_works(self):
        result = self.bridge.change_own_password("operator", "operator", "newpass", "newpass")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.verify("operator", "newpass"), "operator")

    def test_manager_can_change_without_old_password(self):
        result = self.bridge.change_own_password("operator", "", "newpass", "newpass",
                                                 can_manage_users=True)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.verify("operator", "newpass"), "operator")

    def test_short_password_is_rejected(self):
        result = self.bridge.change_own_password("operator", "operator", "12", "12")
        self.assertFalse(result["ok"])
        self.assertEqual(self.store.verify("operator", "operator"), "operator")

    def test_mismatch_is_rejected(self):
        result = self.bridge.change_own_password("operator", "operator", "newpass", "other")
        self.assertFalse(result["ok"])
        self.assertEqual(self.store.verify("operator", "operator"), "operator")

    def test_success_is_logged(self):
        self.bridge.change_own_password("operator", "operator", "newpass", "newpass")
        events = self.store.list_events(limit=20)
        self.assertTrue(any(e["action"] == "password_change" and e["username"] == "operator"
                            for e in events))

    def test_unknown_user_is_rejected(self):
        result = self.bridge.change_own_password("ghost", "x", "newpass", "newpass",
                                                 can_manage_users=True)
        self.assertFalse(result["ok"])


class TestRecover(SessionBase):
    def _bridge_with_token(self):
        """پل بازیابی با فایل توکن واقعی در پوشهٔ موقت تست."""
        token_path = os.path.join(self.tmp.name, "admin_recovery.token")
        token = recovery_token.ensure_token(token_path)
        bridge = session_bridge.SessionBridge(self.db, self.store,
                                              recovery_token_path=token_path)
        return bridge, token

    def test_recover_refuses_without_token(self):
        # امنیت (بازبینی ۲۰۲۶-۱۲-۱۳): بدون توکن، هیچ بازنشانی‌ای نباید انجام شود
        self.store.set_password("admin", "forgotten")
        result = self.bridge.recover(None)
        self.assertFalse(result["ok"])
        self.assertIn("توکن", result["message"])
        self.assertEqual(self.store.verify("admin", "forgotten"), "admin")  # رمز دست‌نخورده

    def test_recover_resets_passwords_and_keeps_history(self):
        bridge, token = self._bridge_with_token()
        self.store.set_password("admin", "forgotten")
        self.history.record_event("U1", "f.txt", "PASS", "printed", "PRN")
        result = bridge.recover(token)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.verify("admin", "admin"), "admin")
        self.assertEqual(self.store.verify("operator", "operator"), "operator")
        self.assertEqual(len(self.history.history(limit=50)), 1)

    def test_recover_makes_a_backup_file(self):
        bridge, token = self._bridge_with_token()
        result = bridge.recover(token)
        self.assertTrue(result["ok"])
        self.assertTrue(os.path.isfile(result["backup"]), result.get("backup"))
        self.assertNotEqual(os.path.abspath(result["backup"]), os.path.abspath(self.db))

    def test_recover_message_mentions_default_accounts(self):
        bridge, token = self._bridge_with_token()
        result = bridge.recover(token)
        self.assertIn("admin", result["message"])


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        with open(os.path.join(CODE_DIR, "session_bridge.py"), encoding="utf-8") as fh:
            src = fh.read()
        for banned in ("import tkinter", "import webview", "http.server", "import webbrowser"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل نشست باشد")

    def test_password_is_never_returned(self):
        with open(os.path.join(CODE_DIR, "session_bridge.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn('"password"', src, "پل نباید رمز را در خروجی برگرداند")


if __name__ == "__main__":
    unittest.main()
