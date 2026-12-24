#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ «ذخیره» و «تغییر رمز» یکی شده‌اند — ۱.۶۶.۱۱۸.

خواستهٔ صاحب پروژه:

    «من دنبال اینم که ادغامشون کنم… به نظرم زیاده این کلید تغییر رمز، حالا
     اگر برای کاربر می‌خوای اون می‌تونه داشته باشه اینو، اما کسی که داره رمز
     کاربر اصلی رو تغییر می‌ده که نباید این‌جوری باشه.»

یعنی: در صفحهٔ کاربران (ادمین) یک دکمهٔ «ذخیره» کافی است و رمز هم با همان
نوشته شود؛ «تغییر رمز» فقط برای خودِ کاربر (رمز خودش) بماند.

قاعده‌هایی که این فایل با **اجرای واقعی کد** قفل می‌کند:

۱) کادر رمز پر باشد ← با «ذخیره» هم تنظیمات و هم رمز نوشته می‌شوند.
۲) کادر رمز خالی باشد ← رمزِ فعلی دست‌نخورده می‌ماند (هیچ‌وقت پاک نمی‌شود).
۳) رمز نامعتبر (کوتاه / تکرارِ ناهم‌خوان) ← **هیچ‌چیز** نوشته نمی‌شود؛
   نه رمز و نه تنظیمات (حالتِ نصفه نداریم) و پیام روشن می‌آید.
۴) قفل‌های امنیتیِ دکمهٔ قدیمی هم در مسیر تازه هست: کسی جز «admin» نمی‌تواند
   رمزِ حساب admin را عوض کند.
۵) رویدادِ «تغییر رمز» در لاگ حساب جداگانه ثبت می‌شود (سابقهٔ امنیتی حفظ شود).
۶) «تغییر رمزِ خودِ کاربر» (پنجرهٔ جدا) دست‌نخورده کار می‌کند.

اجرا:  python3 Printer/Tester/test_users_password_merge.py -v
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth           # noqa: E402
import session_bridge  # noqa: E402
import ui_bridge      # noqa: E402

OLD_PW = "Old1234!"
NEW_PW = "New9999!"


class MergeCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict-pw-merge-")
        self.db = os.path.join(self.folder, "ict_printer.db")
        auth.UserStore(self.db)
        self.bridge("admin").create_user({"username": "ali", "password": OLD_PW,
                                          "role": "operator", "code": "1",
                                          "permissions": ["history"]})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    # -- کمکی ---------------------------------------------------------------
    def bridge(self, actor="admin"):
        return ui_bridge.UsersBridge(auth.UserStore(self.db), current_user=actor)

    def payload(self, **extra):
        data = {"username": "ali", "new_username": "ali", "role": "operator",
                "code": "1", "dup_quota_daily": "0", "permissions": ["history"],
                "dedup_parts": ["serial"], "current": "admin"}
        data.update(extra)
        return data

    def verify(self, password=OLD_PW, username="ali"):
        return auth.UserStore(self.db).verify(username, password)

    def user(self, username="ali"):
        return auth.UserStore(self.db).get_user(username)


class TestPasswordIsSavedWithTheSaveButton(MergeCase):
    def test_password_and_settings_are_written_together(self):
        result = self.bridge().update_user(self.payload(
            role="quality", code="42", password=NEW_PW, confirm=NEW_PW))
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertIn("رمز", result.get("message", ""),
                      "پیام باید بگوید رمز هم عوض شد")
        self.assertIsNone(self.verify(OLD_PW), "رمز قبلی باید دیگر کار نکند")
        self.assertEqual(self.verify(NEW_PW), "quality", "رمز تازه باید کار کند")
        self.assertEqual(self.user()["code"], "42", "تنظیمات هم باید ذخیره شود")

    def test_new_password_survives_restart(self):
        self.bridge().update_user(self.payload(password=NEW_PW, confirm=NEW_PW))
        for _ in range(2):                       # دو بار بستن و باز کردن
            self.assertIsNone(auth.UserStore(self.db).verify("ali", OLD_PW))
            self.assertEqual(auth.UserStore(self.db).verify("ali", NEW_PW), "operator")

    def test_empty_password_boxes_leave_the_password_untouched(self):
        self.bridge().update_user(self.payload(password="", confirm=""))
        self.assertEqual(self.verify(OLD_PW), "operator",
                         "کادرِ خالی یعنی «رمز را دست نزن»")
        # و اگر کادرها اصلاً فرستاده نشوند (نسخهٔ قدیمیِ رابط) هم همین‌طور
        self.bridge().update_user(self.payload(role="network"))
        self.assertEqual(self.verify(OLD_PW), "network",
                         "رمز باید همان رمزِ قبلی بماند (نقش عوض شده)")

    def test_whitespace_only_password_is_treated_as_empty(self):
        self.bridge().update_user(self.payload(password="   ", confirm="   "))
        self.assertEqual(self.verify(OLD_PW), "operator")


class TestInvalidPasswordWritesNothing(MergeCase):
    def _assert_nothing_changed(self):
        self.assertEqual(self.verify(OLD_PW), "operator", "رمز نباید عوض شده باشد")
        user = self.user()
        self.assertEqual(user["role"], "operator", "نقش نباید عوض شده باشد")
        self.assertEqual(user["code"], "1", "کد نباید عوض شده باشد")

    def test_mismatched_confirmation_refuses_the_whole_save(self):
        result = self.bridge().update_user(self.payload(
            role="quality", code="99", password=NEW_PW, confirm="different"))
        self.assertFalse(result.get("ok"))
        self.assertIn("تکرار", result.get("message", ""))
        self._assert_nothing_changed()

    def test_short_password_refuses_the_whole_save(self):
        result = self.bridge().update_user(self.payload(
            role="quality", code="99", password="12", confirm="12"))
        self.assertFalse(result.get("ok"))
        self.assertIn("۴", result.get("message", ""))
        self._assert_nothing_changed()


class TestSameGuardsAsBefore(MergeCase):
    def test_only_real_admin_can_change_the_admin_password(self):
        self.bridge().create_user({"username": "mgr", "password": "Mgr1234!",
                                   "role": "operator",
                                   "permissions": ["manage_users", "history"]})
        result = self.bridge("mgr").update_user({
            "username": "admin", "role": "admin", "permissions": ["history"],
            "password": "Hack1234", "confirm": "Hack1234", "current": "mgr"})
        self.assertFalse(result.get("ok"))
        self.assertIn("ادمین", result.get("message", ""))
        self.assertEqual(self.verify("admin", "admin"), "admin",
                         "رمز حساب admin نباید عوض شده باشد")

    def test_old_change_password_endpoint_still_works(self):
        """بیرون از این صفحه (رابط قدیمی/Tk) همان متد قبلی هنوز کار می‌کند."""
        result = self.bridge().change_password({"username": "ali",
                                               "password": NEW_PW,
                                               "confirm": NEW_PW})
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertEqual(self.verify(NEW_PW), "operator")

    def test_user_can_still_change_own_password(self):
        """«اگر برای کاربر می‌خوای، اون می‌تونه داشته باشه اینو» — مسیر خودش."""
        session = session_bridge.SessionBridge(self.db, auth.UserStore(self.db), True)
        result = session.change_own_password("ali", OLD_PW, NEW_PW, NEW_PW,
                                             can_manage_users=False)
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertEqual(self.verify(NEW_PW), "operator")

    def test_own_password_requires_the_old_one(self):
        session = session_bridge.SessionBridge(self.db, auth.UserStore(self.db), True)
        result = session.change_own_password("ali", "wrong-one", NEW_PW, NEW_PW,
                                             can_manage_users=False)
        self.assertFalse(result.get("ok"))
        self.assertEqual(self.verify(OLD_PW), "operator")


class TestAuditTrail(MergeCase):
    def _events(self, action):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in conn.execute(
                "SELECT username, action, detail FROM account_events WHERE action=?",
                (action,))]
        finally:
            conn.close()

    def test_password_change_is_still_its_own_event(self):
        self.bridge().update_user(self.payload(password=NEW_PW, confirm=NEW_PW))
        changes = self._events("password_change")
        self.assertEqual(len(changes), 1, "رویداد «تغییر رمز» باید ثبت شود")
        self.assertEqual(changes[0]["username"], "ali")
        self.assertTrue(self._events("user_update"), "رویداد «ویرایش کاربر» هم بماند")

    def test_save_without_password_logs_only_the_edit(self):
        self.bridge().update_user(self.payload(role="quality"))
        self.assertEqual(self._events("password_change"), [],
                         "بدون رمز نباید رویدادِ تغییر رمز ثبت شود")
        self.assertTrue(self._events("user_update"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
