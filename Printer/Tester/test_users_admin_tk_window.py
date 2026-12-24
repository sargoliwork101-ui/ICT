# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست عملیات پنجرهٔ کاربران Tk — قفل ادمین و سقف دسترسی (۱.۶۶.۱۲۱)
# -------------------------------------------------------------------
"""قانون ۲: کد واقعی، نه grep.

دکمه‌های پنجرهٔ Tk («افزودن کاربر»، «ذخیره»، «تغییر رمز»، «حذف کاربر») همگی
توابع `users_admin.add_user_account` / `update_user_account` /
`change_user_password` / `remove_user_account` را صدا می‌زنند. این تست‌ها همان
توابع را با دیتابیس واقعی اجرا می‌کنند:

۱) کاربرِ غیر ادمین نمی‌تواند رمز/نقش/حذفِ حساب ادمین را عوض کند.
۲) نمی‌تواند مجوزی بدهد که خودش ندارد (والد و فرزند).
۳) در حد خودش می‌تواند کاربر بسازد.
۴) حساب ادمین در فهرست `visible_rows` برای غیر ادمین نیست.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "Code")))

import auth              # noqa: E402
import permissions as perms   # noqa: E402
import users_policy      # noqa: E402

# روی این سیستم Tk نصب نیست؛ مثل بقیهٔ تست‌های رابط Tk، tkinter جعلی نصب می‌شود
# تا خودِ `users_admin` (همان کدی که دکمه‌ها را می‌سازد) قابل import و آزمون باشد.
sys.path.insert(0, HERE)
import helpers           # noqa: E402

helpers.install_fake_tkinter()
import users_admin       # noqa: E402


class UsersAdminBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "admin.db")
        self.users = auth.UserStore(self.db)
        ok, _ = self.users.create_user("parent", "1234", "operator",
                                       permissions=["print", "manage_users"])
        self.assertTrue(ok)
        ok, _ = self.users.create_user("child", "1234", "operator", permissions=["print"])
        self.assertTrue(ok)

    def tearDown(self):
        self.tmp.cleanup()


class TestAdminIsLocked(UsersAdminBase):
    def test_password_of_admin_cannot_be_changed_by_non_admin(self):
        ok, message = users_admin.change_user_password(self.users, "parent", "admin",
                                                       "9999", "9999")
        self.assertFalse(ok)
        self.assertIn("ادمین", message)
        self.assertTrue(self.users.verify("admin", "admin"), "رمز ادمین عوض شد!")
        self.assertFalse(self.users.verify("admin", "9999"))

    def test_admin_cannot_be_edited_or_deleted_by_non_admin(self):
        ok, message = users_admin.update_user_account(self.users, "parent", "admin",
                                                     "operator", permissions=["print"])
        self.assertFalse(ok)
        self.assertEqual(self.users.get_user("admin")["role"], "admin")
        ok, message = users_admin.remove_user_account(self.users, "parent", "admin")
        self.assertFalse(ok)
        self.assertIsNotNone(self.users.get_user("admin"))

    def test_admin_can_change_its_own_password(self):
        ok, message = users_admin.change_user_password(self.users, "admin", "admin",
                                                       "New1234!", "New1234!")
        self.assertTrue(ok, message)
        self.assertTrue(self.users.verify("admin", "New1234!"))

    def test_nobody_can_create_or_promote_to_admin(self):
        ok, message = users_admin.add_user_account(self.users, "parent", "evil",
                                                   "1234", "admin", permissions=None)
        self.assertFalse(ok)
        self.assertIsNone(self.users.get_user("evil"))
        ok, message = users_admin.update_user_account(self.users, "parent", "child",
                                                     "admin", permissions=None)
        self.assertFalse(ok)
        self.assertEqual(self.users.get_user("child")["role"], "operator")


class TestPrivilegeCeiling(UsersAdminBase):
    def test_cannot_grant_a_permission_it_does_not_have(self):
        ok, message = users_admin.add_user_account(
            self.users, "parent", "newkid", "1234", "operator",
            permissions=["print", "settings"])
        self.assertFalse(ok)
        self.assertIn("ندارید", message)
        self.assertIsNone(self.users.get_user("newkid"))

    def test_can_create_within_its_own_permissions(self):
        ok, message = users_admin.add_user_account(
            self.users, "parent", "newkid", "1234", "operator",
            permissions=["print", "manage_users"])
        self.assertTrue(ok, message)
        created = self.users.get_user("newkid")
        self.assertIsNotNone(created)
        self.assertEqual(set(created["permissions"]), {"print", "manage_users"})

    def test_cannot_edit_a_higher_user(self):
        ok, _ = self.users.create_user("boss", "1234", "maintenance",
                                       permissions=["print", "settings", "manage_users"])
        self.assertTrue(ok)
        done, message = users_admin.update_user_account(self.users, "parent", "boss",
                                                        "maintenance", permissions=["print"])
        self.assertFalse(done)
        self.assertIn("بالاتر", message)
        self.assertEqual(set(self.users.get_user("boss")["permissions"]),
                         {"print", "settings", "manage_users"})


class TestAdminIsInvisible(UsersAdminBase):
    def test_admin_row_is_not_in_the_tk_list_for_non_admin(self):
        rows = self.users.list_users_detailed()
        names = [row["username"] for row in users_policy.visible_rows(rows, False)]
        self.assertNotIn("admin", names)
        self.assertIn("parent", names)
        self.assertIn("admin", [row["username"] for row in users_policy.visible_rows(rows, True)])

    def test_role_list_of_the_window_excludes_admin_for_non_admin(self):
        # همان محاسبه‌ای که پنجره برای کمبوباکس نقش می‌کند
        is_admin, _perms, _dedup_ok = users_policy.actor(self.users, "parent")
        roles = list(perms.ROLES) if is_admin else \
            [role for role in perms.ROLES if role != users_policy.ADMIN]
        self.assertNotIn("admin", roles)
        self.assertIn("operator", roles)


if __name__ == "__main__":
    unittest.main()
