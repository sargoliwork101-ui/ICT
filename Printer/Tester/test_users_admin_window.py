# -*- coding: utf-8 -*-
"""تست عملکردی پنجرهٔ مدیریت کاربران با tkinter جعلی (بدون نمایشگر).

tkinter در محیط تست نصب نیست؛ یک نسخهٔ سبک از آن جایگزین می‌شود تا مسیر واقعی
دکمه‌های «افزودن کاربر / ذخیرهٔ نقش و کد / تغییر رمز / حذف» اجرا و بررسی شود.
این تست‌ها فقط رفتار منطقی را می‌سنجند؛ ظاهر پنجره باید روی ویندوز دیده شود.
"""
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402  (Code را به sys.path اضافه می‌کند)

# ---------------------------------------------------------------------------
# tkinter جعلی
# ---------------------------------------------------------------------------
from tk_stubs import (CREATED, MESSAGEBOX, Button, Combobox, Entry, Label,
                      Toplevel, Treeview, Widget)
import tk_stubs      # noqa: E402
tk_stubs.install()

import auth          # noqa: E402
import users_admin   # noqa: E402


class UsersWindowTest(unittest.TestCase):
    def setUp(self):
        CREATED.clear()
        MESSAGEBOX["answer"] = True
        MESSAGEBOX["calls"].clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_users_win_")
        self.users = auth.UserStore(os.path.join(self.tmp, "test.db"))
        self.changed = []
        self.parent = Toplevel()
        self.win = users_admin.open_users_window(
            self.parent, self.users, "admin", on_changed=lambda: self.changed.append(1))
        self.tree = next(w for w in CREATED if isinstance(w, Treeview))
        self.entries = [w for w in CREATED if isinstance(w, Entry)]
        self.status = next(w for w in CREATED
                           if isinstance(w, Label) and w.master is self.win
                           and w.kw.get("anchor") == "e")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------- کمکی‌ها
    def button(self, text_part):
        for widget in CREATED:
            if isinstance(widget, Button) and text_part in widget.kw.get("text", ""):
                return widget
        raise AssertionError(f"دکمهٔ «{text_part}» پیدا نشد")

    def var(self, index):
        return self.entries[index].kw["textvariable"]

    def var_username(self):
        return self.var(0)

    def var_code(self):
        return self.var(1)

    def var_password(self):
        return self.var(2)

    def var_confirm(self):
        return self.var(3)

    def reopen(self, current="admin"):
        """پنجره را دوباره باز می‌کند (جدول از دیتابیس تازه خوانده می‌شود)."""
        self.win.destroy()
        CREATED.clear()
        self.win = users_admin.open_users_window(self.parent, self.users, current)
        self.tree = next(w for w in CREATED if isinstance(w, Treeview))
        self.entries = [w for w in CREATED if isinstance(w, Entry)]
        self.status = next(w for w in CREATED
                           if isinstance(w, Label) and w.master is self.win
                           and w.kw.get("anchor") == "e")
        return self.win

    def select(self, username):
        item = self.tree.row_of(username)
        if item is None:  # کاربر بعد از باز شدن پنجره ساخته شده → تازه‌سازی
            self.reopen()
            item = self.tree.row_of(username)
        self.assertIsNotNone(item, f"«{username}» در جدول نیست")
        self.tree.selection_set((item,))
        self.tree.binds["<<TreeviewSelect>>"](None)

    # ------------------------------------------------------------- تست‌ها
    def test_window_lists_existing_users(self):
        self.assertIsNotNone(self.tree.row_of("admin"))
        self.assertIsNotNone(self.tree.row_of("operator"))
        text = self.tree.item(self.tree.row_of("admin"), "values")
        self.assertEqual(text[0], "admin")
        self.assertEqual(text[1], "ادمین")

    def test_add_user_with_code(self):
        self.var_username().set("ali")
        self.var_code().set("1024")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()

        user = self.users.get_user("ali")
        self.assertIsNotNone(user)
        self.assertEqual(user["code"], "1024")
        self.assertEqual(self.users.verify("ali", "pass1234"), "operator")
        self.assertIsNotNone(self.tree.row_of("ali"))
        self.assertIn("ساخته شد", self.status.kw.get("text", ""))
        self.assertTrue(self.changed, "on_changed صدا زده نشد")

    def test_add_user_validation_error_is_shown(self):
        self.var_username().set("ab")
        self.var_password().set("1234")
        self.button("افزودن کاربر").invoke()
        self.assertIsNone(self.users.get_user("ab"))
        self.assertNotEqual(self.status.kw.get("text", ""), "")
        self.assertEqual(self.status.kw.get("fg"), tk_stubs.PALETTE["ERROR"])

    def test_selection_fills_form_with_code(self):
        ok, _ = self.users.create_user("sara", "pass1234", "operator", code="S-9")
        self.assertTrue(ok)
        self.reopen()
        self.select("sara")
        self.assertEqual(self.var_username().get(), "sara")
        self.assertEqual(self.var_code().get(), "S-9")
        self.assertEqual(self.var_password().get(), "")

    def test_empty_code_shows_dash_but_reads_empty(self):
        self.select("admin")
        row = self.tree.item(self.tree.row_of("admin"), "values")
        self.assertEqual(row[2], "—")
        self.assertEqual(self.var_code().get(), "")

    def test_save_updates_code_and_role(self):
        self.assertTrue(self.users.create_user("reza", "pass1234", "operator")[0])
        self.select("reza")
        self.var_code().set("R-77")
        self._role_var().set("ادمین")
        self.button("ذخیره").invoke()

        user = self.users.get_user("reza")
        self.assertEqual(user["code"], "R-77")
        self.assertEqual(user["role"], "admin")
        self.assertIn("ذخیره شد", self.status.kw.get("text", ""))

    def test_save_without_selection_warns(self):
        self.var_code().set("X")
        self.button("ذخیره").invoke()
        self.assertIn("انتخاب", self.status.kw.get("text", ""))

    def test_reset_password(self):
        self.assertTrue(self.users.create_user("nina", "pass1234", "operator")[0])
        self.select("nina")
        self.var_password().set("newpass9")
        self.var_confirm().set("newpass9")
        self.button("تغییر رمز").invoke()
        self.assertEqual(self.users.verify("nina", "newpass9"), "operator")
        self.assertIsNone(self.users.verify("nina", "pass1234"))

    def test_reset_password_mismatch(self):
        self.assertTrue(self.users.create_user("nina", "pass1234", "operator")[0])
        self.select("nina")
        self.var_password().set("newpass9")
        self.var_confirm().set("other")
        self.button("تغییر رمز").invoke()
        self.assertIn("یکسان نیست", self.status.kw.get("text", ""))
        self.assertEqual(self.users.verify("nina", "pass1234"), "operator")

    def test_delete_asks_for_confirmation(self):
        self.assertTrue(self.users.create_user("omid", "pass1234", "operator")[0])
        MESSAGEBOX["answer"] = False
        self.select("omid")
        self.button("حذف کاربر").invoke()
        self.assertIsNotNone(self.users.get_user("omid"))
        self.assertTrue(MESSAGEBOX["calls"], "تأیید حذف پرسیده نشد")

    def test_delete_current_user_blocked(self):
        self.assertTrue(self.users.create_user("boss", "pass1234", "admin")[0])
        self.reopen(current="boss")
        self.select("boss")
        self.button("حذف کاربر").invoke()
        self.assertIn("خودتان", self.status.kw.get("text", ""))
        self.assertIsNotNone(self.users.get_user("boss"))

    def test_delete_removes_user_and_refreshes(self):
        self.assertTrue(self.users.create_user("omid", "pass1234", "operator")[0])
        self.select("omid")
        self.button("حذف کاربر").invoke()
        self.assertIsNone(self.users.get_user("omid"))
        self.assertIsNone(self.tree.row_of("omid"))

    def _role_var(self):
        for widget in CREATED:
            if isinstance(widget, Combobox):
                return widget.kw["textvariable"]
        raise AssertionError("کمبوباکس نقش پیدا نشد")


if __name__ == "__main__":
    unittest.main(verbosity=2)
