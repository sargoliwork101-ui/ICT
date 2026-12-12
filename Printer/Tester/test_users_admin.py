# -*- coding: utf-8 -*-
"""تست صفحهٔ مدیریت کاربران (users_admin.py) — بدون نیاز به نمایشگر.

tkinter در این محیط نصب نیست، پس این ماژول (که یک پنجره می‌سازد) import نمی‌شود؛
به‌جای آن قراردادهای فایل بررسی می‌شود:
- وجود تابع open_users_window با پارامترهای لازم
- استفاده از API امن auth (create/update/delete/set_password)
- نبود هیچ منبع اینترنتی
و در کنارش رفتار همان APIها در test_auth.py تست می‌شود.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
import helpers  # noqa: F401

PATH = os.path.join(CODE_DIR, "users_admin.py")


class TestUsersAdminModule(unittest.TestCase):
    def setUp(self):
        self.source = open(PATH, encoding="utf-8").read()

    def test_file_exists_and_is_window_module(self):
        self.assertIn("def open_users_window(parent, users, current_username, on_changed=None)",
                      self.source)

    def test_uses_userstore_management_api(self):
        for call in ("create_user(", "update_user(", "delete_user(",
                     "set_password(", "list_users_detailed("):
            self.assertIn(call, self.source, f"{call} در صفحهٔ مدیریت کاربران نیست")

    def test_has_all_admin_actions(self):
        for label in ("افزودن کاربر", "ذخیرهٔ نقش، کد، دسترسی و تکرار", "تغییر رمز", "حذف کاربر"):
            self.assertIn(label, self.source, f"دکمهٔ «{label}» نیست")

    def test_no_external_resources(self):
        for marker in ("http://", "https://", "cdn."):
            self.assertNotIn(marker, self.source)

    def test_uses_theme_module(self):
        self.assertIn("theme.init_window", self.source)
        self.assertIn("theme.flat_button", self.source)

    def test_printer_app_wires_users_button(self):
        app_source = open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8").read()
        self.assertIn("import users_admin", app_source)
        self.assertIn("open_users_window", app_source)
        self.assertIn("btn_users", app_source)
        # اپراتور نباید به مدیریت کاربران دسترسی داشته باشد
        self.assertRegex(app_source, r'btn_users\.config\(state="disabled"\)')

    def test_login_passes_code_to_main_window(self):
        app_source = open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8").read()
        self.assertIn('creds.get("code"', app_source)
        # main() با «حلقهٔ نشست» (۱.۳۴.۰) چندخطی نوشته شده؛ فاصله/شکست خط آزاد است
        self.assertRegex(app_source,
                         r"PrinterApp\(root, username=username, role=role, code=code,\s*"
                         r"permissions=permissions\)")

    def test_printer_app_uses_code_for_label_variable(self):
        app_source = open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8").read()
        self.assertIn('"user": self.user_code', app_source)
        self.assertIn("user=self.user_code", app_source)
        self.assertIn("username=self.username", app_source)

    def test_login_is_enabled_and_returns_code(self):
        cfg = open(os.path.join(CODE_DIR, "config.py"), encoding="utf-8").read()
        self.assertRegex(cfg, r"LOGIN_REQUIRED\s*=\s*True")
        login_src = open(os.path.join(CODE_DIR, "login.py"), encoding="utf-8").read()
        self.assertIn("code_for(", login_src)
        self.assertIn('"code"', login_src)


class TestTemplateHint(unittest.TestCase):
    """راهنمای متغیرها باید {username} را هم نشان دهد و {user} را «کد کاربر» توضیح دهد."""

    def test_hint_mentions_code_and_username(self):
        app_source = open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8").read()
        self.assertIn("{USER}", app_source)
        self.assertIn("{USER-CODE}", app_source)
        self.assertIn("کد کاربر", app_source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
