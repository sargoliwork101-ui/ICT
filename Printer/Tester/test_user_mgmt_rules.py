"""تست قوانین مدیریت کاربران (۱.۵۹.۰):
1. دو بخش در مدیریت کاربران: manage_users + manage_users_dedup (تغییر تشخیص تکرار)
2. سقف دسترسی: کاربر فقط در حد مجوزهای خودش می‌تواند کاربر تعریف/ویرایش کند
3. قفل تنظیمات خودش و ادمین برای غیر ادمین
4. مخفی بودن کامل حساب ادمین از غیر ادمین‌ها
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Code"))

import auth
import dedup
import ui_bridge


class TestUserMgmtRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        self.store = auth.UserStore(self.db)
        # ساخت یک مدیر میانی (غیر ادمین) با مجوز manage_users ولی بدون manage_users_dedup و بدون settings
        ok, _ = self.store.create_user(
            "mgr_basic", "1234", "operator",
            permissions=["print", "history", "manage_users"],
        )
        self.assertTrue(ok)
        # ساخت یک مدیر میانی با مجوز تغییر تشخیص تکرار
        ok, _ = self.store.create_user(
            "mgr_dedup", "1234", "operator",
            permissions=["print", "history", "manage_users", "manage_users_dedup"],
        )
        self.assertTrue(ok)
        # ساخت یک کاربر معمولی زیر دست
        ok, _ = self.store.create_user(
            "worker1", "1234", "operator",
            permissions=["print"],
            dedup_parts=["serial"],
        )
        self.assertTrue(ok)
        # ساخت یک کاربر با دسترسی بالاتر (settings)
        ok, _ = self.store.create_user(
            "tech_high", "1234", "maintenance",
            permissions=["print", "settings"],
        )
        self.assertTrue(ok)

    def tearDown(self):
        self.tmp.cleanup()

    def test_admin_is_hidden_from_non_admin(self):
        br = ui_bridge.UsersBridge(self.store, current_user="mgr_basic")
        snap = br.snapshot()
        usernames = [u["username"] for u in snap["users"]]
        self.assertNotIn("admin", usernames)
        self.assertNotIn("admin", snap["roles"])
        self.assertFalse(snap["actor_is_admin"])
        self.assertFalse(snap["can_change_dedup"])

        # ولی خود ادمین همه را می‌بیند
        br_admin = ui_bridge.UsersBridge(self.store, current_user="admin")
        snap_admin = br_admin.snapshot()
        self.assertIn("admin", [u["username"] for u in snap_admin["users"]])
        self.assertIn("admin", snap_admin["roles"])
        self.assertTrue(snap_admin["actor_is_admin"])
        self.assertTrue(snap_admin["can_change_dedup"])

    def test_non_admin_cannot_touch_admin_or_self(self):
        br = ui_bridge.UsersBridge(self.store, current_user="mgr_basic")
        # ساخت ادمین ممنوع
        res = br.create_user({"username": "evil_admin", "password": "1234", "role": "admin"})
        self.assertFalse(res["ok"])
        # ویرایش ادمین ممنوع
        res = br.update_user({"username": "admin", "role": "operator", "permissions": ["print"]})
        self.assertFalse(res["ok"])
        # تغییر رمز ادمین ممنوع
        res = br.change_password({"username": "admin", "password": "9999", "confirm": "9999"})
        self.assertFalse(res["ok"])
        # حذف ادمین ممنوع
        res = br.delete_user({"username": "admin"})
        self.assertFalse(res["ok"])
        # ویرایش خودش ممنوع
        res = br.update_user({"username": "mgr_basic", "role": "operator", "permissions": ["print"]})
        self.assertFalse(res["ok"])

    def test_privilege_ceiling(self):
        br = ui_bridge.UsersBridge(self.store, current_user="mgr_basic")
        # دادن مجوز settings (که خودش ندارد) رد می‌شود
        res = br.create_user({
            "username": "new_over", "password": "1234", "role": "operator",
            "permissions": ["print", "settings"],
        })
        self.assertFalse(res["ok"])
        # دادن مجوز در حد خودش موفق می‌شود
        res = br.create_user({
            "username": "new_ok", "password": "1234", "role": "operator",
            "permissions": ["print", "history"],
        })
        self.assertTrue(res["ok"])
        # ویرایش کاربر بالادست (tech_high که settings دارد) رد می‌شود
        res = br.update_user({"username": "tech_high", "role": "maintenance", "permissions": ["print"]})
        self.assertFalse(res["ok"])
        res = br.delete_user({"username": "tech_high"})
        self.assertFalse(res["ok"])

    def test_dedup_permission_separation(self):
        # mgr_basic مجوز manage_users_dedup ندارد -> dedup_parts تغییر نمی‌کند
        br_basic = ui_bridge.UsersBridge(self.store, current_user="mgr_basic")
        res = br_basic.update_user({
            "username": "worker1", "role": "operator",
            "permissions": ["print"],
            "dedup_parts": ["serial", "date", "time"],
        })
        self.assertTrue(res["ok"])
        w1 = self.store.get_user("worker1")
        self.assertEqual(list(w1["dedup_parts"]), ["serial"])

        # mgr_dedup مجوز manage_users_dedup دارد -> می‌تواند تغییر دهد
        br_dedup = ui_bridge.UsersBridge(self.store, current_user="mgr_dedup")
        res = br_dedup.update_user({
            "username": "worker1", "role": "operator",
            "permissions": ["print"],
            "dedup_parts": ["serial", "date"],
        })
        self.assertTrue(res["ok"])
        w1 = self.store.get_user("worker1")
        self.assertEqual(list(w1["dedup_parts"]), ["serial", "date"])


if __name__ == "__main__":
    unittest.main()
