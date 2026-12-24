# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «والد و فرزند» + قفل ادمین — نسخهٔ ۱.۶۶.۱۲۱
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): قاعدهٔ صاحب پروژه روی دیتابیس واقعی و کد واقعی.

خواستهٔ صاحب پروژه:
۱) «هر کاربری که می‌تونه کاربر تعریف کنه نباید بتونه از حد دسترسی خودش بیشتر به
   کاربرهای زیر دستش دسترسی بده، مثل والد و فرزند.»
۲) «هیچ کسی هم غیر از ادمین نمی‌تونه تغییری برای ادمین بده و اصلا نام کاربری و
   یوزر ادمین مجموعه هم نمی‌تونه هیچ کسی ببینه.»

پیش از این، قواعد ۱ و ۲ فقط در رابط تازه (`ui_bridge.UsersBridge`) بود؛ پنجرهٔ
Tk (`users_admin`) هیچ‌کدام را نداشت و راهِ دور زدن بود (تغییر رمز ادمین، یا دادن
مجوزی که خودِ مدیر نداشت). این تست‌ها هر دو مسیر را می‌سنجند.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "Code"))

import auth              # noqa: E402
import backup            # noqa: E402
import logs_bridge       # noqa: E402
import permissions as perms   # noqa: E402
import session_bridge    # noqa: E402
import storage           # noqa: E402
import ui_bridge         # noqa: E402
import users_policy      # noqa: E402


class PolicyBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "policy.db")
        self.store = auth.UserStore(self.db)      # ادمین پیش‌فرض ساخته می‌شود
        self.assertTrue(self.store.verify("admin", "admin"))
        # مدیر میانی: مجوز «مدیریت کاربران» + چاپ و تاریخچه (بدون settings)
        ok, _ = self.store.create_user("parent", "1234", "operator",
                                       permissions=["print", "history", "manage_users"])
        self.assertTrue(ok)
        # فرزندِ زیر دستِ همان مدیر
        ok, _ = self.store.create_user("child", "1234", "operator",
                                       permissions=["print"])
        self.assertTrue(ok)
        # کاربری با دسترسی بالاتر از مدیر میانی
        ok, _ = self.store.create_user("boss", "1234", "maintenance",
                                       permissions=["print", "settings", "manage_users"])
        self.assertTrue(ok)

    def tearDown(self):
        self.tmp.cleanup()


class TestPrivilegeCeiling(PolicyBase):
    """۱) سقف دسترسی: فرزند هرگز از والدش بالاتر نمی‌شود."""

    def test_parent_cannot_grant_a_permission_it_does_not_have(self):
        guard = users_policy.check_create(self.store, "parent", "operator",
                                          ["print", "settings"])
        self.assertFalse(guard["ok"])
        self.assertIn("ندارید", guard["message"])
        self.assertIn("تنظیمات برنامه", guard["message"])

    def test_parent_can_grant_within_its_own_permissions(self):
        guard = users_policy.check_create(self.store, "parent", "operator",
                                          ["print", "history", "manage_users"])
        self.assertTrue(guard["ok"], guard["message"])
        ok, _ = self.store.create_user("grandchild", "1234", "operator",
                                       permissions=["print", "history"])
        self.assertTrue(ok)

    def test_child_cannot_raise_itself_through_the_parent(self):
        # فرزند با مجوز مدیریت کاربران نمی‌تواند به خودش settings بدهد
        guard = users_policy.check_update(self.store, "parent", "child",
                                          role="operator", permissions=["print", "settings"])
        self.assertFalse(guard["ok"])

    def test_defaults_of_a_new_role_are_also_checked(self):
        # پیش‌فرض نقش operator = history + view_codes؛ والدی که view_codes ندارد
        ok, _ = self.store.create_user("parent2", "1234", "operator",
                                       permissions=["print", "manage_users"])
        self.assertTrue(ok)
        guard = users_policy.check_create(self.store, "parent2", "operator", None)
        self.assertFalse(guard["ok"])
        self.assertIn("دیدن کد کاربران", guard["message"])

    def test_cannot_edit_or_delete_a_higher_user(self):
        self.assertFalse(users_policy.check_update(self.store, "parent", "boss",
                                                   role="maintenance",
                                                   permissions=["print"])["ok"])
        self.assertTrue(users_policy.check_delete(self.store, "parent", "boss"))
        self.assertEqual(users_policy.check_delete(self.store, "parent", "boss"),
                         users_policy.MSG_DELETE_HIGHER)

    def test_cannot_edit_itself(self):
        guard = users_policy.check_update(self.store, "parent", "parent",
                                          role="operator", permissions=["print"])
        self.assertFalse(guard["ok"])
        self.assertEqual(guard["message"], users_policy.MSG_SELF_EDIT)

    def test_without_manage_users_nothing_is_allowed(self):
        self.store.create_user("nobody", "1234", "operator", permissions=["print"])
        self.assertEqual(users_policy.check_manage(self.store, "nobody"),
                         users_policy.MSG_NO_MANAGE)
        self.assertFalse(users_policy.check_create(self.store, "nobody", "operator",
                                                   ["print"])["ok"])

    def test_admin_is_not_limited(self):
        guard = users_policy.check_create(self.store, "admin", "operator", list(perms.KEYS))
        self.assertTrue(guard["ok"], guard["message"])


class TestAdminIsLocked(PolicyBase):
    """۲) هیچ‌کس جز ادمین به حساب ادمین دست نمی‌زند."""

    def test_no_one_can_change_admin_password_but_admin(self):
        self.assertEqual(users_policy.check_password(self.store, "parent", "admin"),
                         users_policy.MSG_ADMIN_HIDDEN)
        self.assertEqual(users_policy.check_password(self.store, "admin", "admin"), "")

    def test_no_one_can_edit_or_delete_admin(self):
        self.assertFalse(users_policy.check_update(self.store, "parent", "admin",
                                                   role="operator",
                                                   permissions=["print"])["ok"])
        self.assertEqual(users_policy.check_delete(self.store, "parent", "admin"),
                         users_policy.MSG_ADMIN_HIDDEN)

    def test_nobody_can_make_a_new_admin_account(self):
        guard = users_policy.check_create(self.store, "parent", "admin", None)
        self.assertFalse(guard["ok"])
        self.assertEqual(guard["message"], users_policy.MSG_CREATE_ADMIN)
        guard = users_policy.check_update(self.store, "parent", "child", role="admin")
        self.assertFalse(guard["ok"])
        self.assertEqual(guard["message"], users_policy.MSG_SET_ADMIN)

    def test_admin_can_manage_admin(self):
        self.assertTrue(users_policy.check_update(self.store, "admin", "admin",
                                                  role="admin")["ok"])
        self.assertEqual(users_policy.check_password(self.store, "admin", "admin"), "")


class TestAdminIsInvisible(PolicyBase):
    """۳) نام کاربری ادمین برای غیر ادمین هیچ‌جا دیده نمی‌شود."""

    def test_users_list_hides_admin_for_non_admin(self):
        rows = self.store.list_users_detailed()
        names = [row["username"] for row in users_policy.visible_rows(rows, False)]
        self.assertNotIn("admin", names)
        self.assertIn("parent", names)
        names_admin = [row["username"] for row in users_policy.visible_rows(rows, True)]
        self.assertIn("admin", names_admin)

    def test_may_see_username(self):
        self.assertTrue(users_policy.may_see_username(self.store, "admin", "admin"))
        self.assertFalse(users_policy.may_see_username(self.store, "parent", "admin"))
        self.assertTrue(users_policy.may_see_username(self.store, "parent", "child"))

    def test_login_prefill_never_shows_admin(self):
        self.assertEqual(users_policy.prefill_username(self.store, "admin"), "")
        self.assertEqual(users_policy.prefill_username(self.store, "parent"), "parent")
        self.assertEqual(users_policy.prefill_for_db(self.db, "admin"), "")

    def test_session_bridge_does_not_prefill_admin(self):
        auth.remember_username(self.db, "admin")
        self.assertEqual(auth.remembered_username(self.db), "admin")     # ذخیره سرِ جایش
        bridge = session_bridge.SessionBridge(self.db, self.store)
        self.assertEqual(bridge.status()["remembered"], "")
        auth.remember_username(self.db, "parent")
        self.assertEqual(bridge.status()["remembered"], "parent")

    def test_login_log_masks_admin_for_non_admin(self):
        auth.remember_username(self.db, "admin")
        self.store.log_event("admin", "login_ok", detail="ورود ادمین")
        logs = logs_bridge.LogsBridge(self.store, storage.PrintHistory(self.db),
                                      current_user="parent")
        data = logs.login_events()
        text = " ".join(str(row.get("username", "")) + " " + str(row.get("detail", ""))
                        for row in data["rows"])
        self.assertNotIn("admin", text.lower())
        # ادمین همان ردیف را با نام کامل می‌بیند
        logs_admin = logs_bridge.LogsBridge(self.store, storage.PrintHistory(self.db),
                                            current_user="admin")
        shown = [row.get("username") for row in logs_admin.login_events()["rows"]]
        self.assertIn("admin", shown)


class TestBothUIsUseTheSameRule(PolicyBase):
    """هر دو رابط (WebView و Tk) از یک قاعدهٔ مشترک می‌خوانند."""

    def test_webview_bridge_refuses_what_policy_refuses(self):
        br = ui_bridge.UsersBridge(self.store, current_user="parent")
        too_much = br.create_user({"username": "sneaky", "password": "1234",
                                   "role": "operator", "permissions": ["print", "settings"]})
        self.assertFalse(too_much["ok"])
        self.assertIsNone(self.store.get_user("sneaky"))
        allowed = br.create_user({"username": "fine", "password": "1234",
                                  "role": "operator", "permissions": ["print"]})
        self.assertTrue(allowed["ok"], allowed.get("message"))
        admin_pass = br.change_password({"username": "admin", "password": "9999",
                                         "confirm": "9999"})
        self.assertFalse(admin_pass["ok"])
        self.assertTrue(self.store.verify("admin", "admin"))     # رمز ادمین دست‌نخورده

    def test_tk_window_uses_users_policy(self):
        source = (HERE.parent / "Code" / "users_admin.py").read_text(encoding="utf-8")
        for call in ("users_policy.check_create", "users_policy.check_update",
                     "users_policy.check_password", "users_policy.check_delete",
                     "users_policy.visible_rows"):
            self.assertIn(call, source)

    def test_operators_panel_hides_admin_for_non_admin(self):
        panel_source = (HERE.parent / "Code" / "operators_panel.py").read_text(encoding="utf-8")
        self.assertIn("users_policy.visible_rows", panel_source)
        self.assertIn("viewer_is_admin", panel_source)


if __name__ == "__main__":
    unittest.main()
