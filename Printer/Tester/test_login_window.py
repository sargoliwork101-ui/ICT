# -*- coding: utf-8 -*-
"""تست عملکردی صفحهٔ ورود (login.py) با tkinter جعلی — بدون نمایشگر.

هدف: مطمئن شویم «کد کاربر» از صفحهٔ ورود به نشست برنامه می‌رسد (چون {user}
روی لیبل از همین مقدار می‌آید) و ورود اشتباه/بسته‌شدن پنجره رفتار درست دارد.
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402  (Code را به sys.path اضافه می‌کند)

from tk_stubs import CREATED, HOOK, MESSAGEBOX, Button, Entry, Label, button  # noqa: E402
import tk_stubs  # noqa: E402
tk_stubs.install()

import auth   # noqa: E402
import login  # noqa: E402


class LoginWindowTest(unittest.TestCase):
    def setUp(self):
        CREATED.clear()
        HOOK["fn"] = None
        MESSAGEBOX["answer"] = True
        MESSAGEBOX["calls"].clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_login_win_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = auth.UserStore(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ کمکی‌ها
    def drive(self, username, password, submit=True):
        """هنگام mainloop، فیلدها را پر می‌کند و دکمهٔ ورود را می‌زند."""
        def hook(_win):
            fields = [w for w in CREATED if isinstance(w, Entry)]
            self.assertEqual(len(fields), 2, "فیلد نام کاربری/رمز پیدا نشد")
            fields[0].kw["textvariable"].set(username)
            fields[1].kw["textvariable"].set(password)
            if submit:
                button("ورود").invoke()
        HOOK["fn"] = hook

    def run_login(self):
        return login.run_login(self.db)

    def error_text(self):
        labels = [w for w in CREATED if isinstance(w, Label)
                  and w.kw.get("fg") == tk_stubs.PALETTE["ERROR"]]
        self.assertTrue(labels, "برچسب خطا در پنجره نیست")
        return labels[-1].kw.get("text", "")

    def drive_checking_prefill(self, expected):
        """فیلد نام کاربری باید از قبل پر باشد؛ بدون ارسال فرم پنجره بسته می‌شود."""
        seen = {}

        def hook(win):
            fields = [w for w in CREATED if isinstance(w, Entry)][-2:]
            seen["user"] = fields[0].kw["textvariable"].get()
            seen["pass"] = fields[1].kw["textvariable"].get()
            win.destroy()

        HOOK["fn"] = hook
        result = login.run_login(self.db)
        self.assertEqual(seen["user"], expected)
        self.assertEqual(seen["pass"], "")
        self.assertIsNone(result)

    # ------------------------------------------------------------ تست‌ها
    def test_username_is_remembered_after_successful_login(self):
        # ۱) یک‌بار ورود موفق؛ ۲) بار بعد فیلد نام کاربری از قبل پر است (۱.۳۴.۰)
        self.assertTrue(self.users.create_user("sara", "pass1234", "operator")[0])
        self.drive("sara", "pass1234")
        self.assertEqual(self.run_login()["username"], "sara")
        self.drive_checking_prefill("sara")

    def test_admin_username_is_never_prefilled_on_the_login_window(self):
        """۱.۶۶.۱۲۱: نام کاربری ادمین حتی روی صفحهٔ ورود هم دیده نمی‌شود."""
        self.drive("admin", "admin")
        self.assertEqual(self.run_login()["username"], "admin")
        self.drive_checking_prefill("")

    def test_remembered_username_falls_back_to_last_successful_event(self):
        """اگر کلید kv نبود، آخرین «ورود موفق» لاگ پیدا و پیش‌پر می‌شود."""
        self.users.log_event("operator", "login_ok")
        self.drive_checking_prefill("operator")
    def test_successful_login_returns_role_and_code(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator", code="1024")[0])
        self.drive("ali", "pass1234")
        result = self.run_login()
        self.assertEqual(result["username"], "ali")
        self.assertEqual(result["role"], "operator")
        self.assertEqual(result["code"], "1024")

    def test_successful_login_is_logged(self):
        self.drive("admin", "admin")
        self.run_login()
        events = self.users.list_events()
        self.assertEqual(events[0]["action"], "login_ok")
        self.assertEqual(events[0]["username"], "admin")
        self.assertTrue(self.users.last_login("admin"))

    def test_failed_login_is_logged_with_reason(self):
        self.drive("admin", "wrong-pass")
        self.run_login()
        events = self.users.list_events()
        self.assertEqual(events[0]["action"], "login_fail")
        self.assertEqual(events[0]["username"], "admin")
        self.assertTrue(events[0]["detail"])
        self.assertNotIn("wrong-pass", str(events[0]))

    def test_login_returns_permissions(self):
        self.assertTrue(self.users.set_permissions("operator", ["print", "folder"])[0])
        self.drive("operator", "operator")
        result = self.run_login()
        self.assertEqual(result["permissions"], ["folder", "print"])

    def test_login_admin_has_all_permissions(self):
        self.drive("admin", "admin")
        result = self.run_login()
        self.assertEqual(len(result["permissions"]), len(auth.perms.KEYS))
        self.assertIn("manage_users", result["permissions"])

    def test_login_without_code_returns_empty_string(self):
        self.drive("admin", "admin")
        result = self.run_login()
        self.assertEqual(result["code"], "")
        self.assertEqual(result["role"], "admin")

    def test_wrong_password_keeps_window_open_and_logs_reason(self):
        self.drive("admin", "wrong-pass")
        result = self.run_login()
        self.assertIsNone(result, "با رمز اشتباه نباید نشستی ساخته شود")
        self.assertIn("اشتباه", self.error_text())
        log_path = os.path.join(self.tmp, "login_debug.log")
        self.assertTrue(os.path.isfile(log_path), "login_debug.log نوشته نشد")
        with open(log_path, encoding="utf-8") as fh:
            logged = fh.read()
        self.assertIn("wrong_password", logged)
        self.assertIn("username='admin'", logged)
        self.assertNotIn("wrong-pass", logged, "رمز نباید هیچ‌جا لاگ شود")

    def test_unknown_user_is_rejected(self):
        self.drive("ghost", "whatever")
        self.assertIsNone(self.run_login())
        with open(os.path.join(self.tmp, "login_debug.log"), encoding="utf-8") as fh:
            self.assertIn("no_such_user", fh.read())

    def test_closing_window_without_login_returns_none(self):
        self.assertIsNone(self.run_login())

    def test_password_field_is_masked(self):
        self.drive("admin", "admin", submit=False)
        self.run_login()
        fields = [w for w in CREATED if isinstance(w, Entry)]
        self.assertEqual(fields[1].kw.get("show"), "●")

    def test_recovery_resets_default_accounts(self):
        # ۱.۵۰.۰ (امنیت): دکمهٔ «فراموشی رمز؟» در صفحهٔ ورود دیگر حساب‌ها را بازنشانی
        # نمی‌کند (فقط پیام تماس با مدیر سیستم نشان می‌دهد؛ بازیابی با توکن امن است).
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator", code="1024")[0])
        self.drive("", "")
        HOOK["fn"] = lambda _win: button("فراموشی").invoke()
        self.run_login()
        store = auth.UserStore(self.db)
        self.assertIsNotNone(store.get_user("ali"), "فراموشی رمز نباید حساب‌ها را پاک کند")

    def test_recovery_cancelled_changes_nothing(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator", code="1024")[0])
        MESSAGEBOX["answer"] = False
        HOOK["fn"] = lambda _win: button("فراموشی").invoke()
        self.run_login()
        store = auth.UserStore(self.db)
        self.assertIsNotNone(store.get_user("ali"))
        self.assertEqual(store.code_for("ali"), "1024")


if __name__ == "__main__":
    unittest.main(verbosity=2)
