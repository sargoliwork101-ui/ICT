#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ «آن‌چه ادمین ذخیره می‌کند، بعد از بستنِ برنامه هم می‌مانَد» — ۱.۶۶.۱۱۷.

درخواست صاحب پروژه (با تصویر صفحهٔ کاربران):

    «توی این صفحه با لاگین ادمین تغییرات رو می‌دم و می‌زنم ذخیره، اما نرم‌افزار
     رو می‌بندم باز می‌کنم برمی‌گرده با حالت قبلش. درستش کن.»

ریشهٔ باگی که پیدا شد: در هر بالا آمدنِ برنامه، هر کاربری که ستونِ مجوزهایش
خالی بود (`''`) مجوزهای **پیش‌فرضِ نقشش** را پس می‌گرفت. خالی‌بودن یعنی «هیچ
مجوزی» — نه «تنظیم‌نشده» — پس برداشتنِ همهٔ تیک‌ها هیچ‌وقت ذخیره نمی‌شد.

این فایل همان رفتار را با **اجرای واقعی کد** می‌سنجد (ذخیره ← بستن ← باز کردن):

۱) برداشتنِ همهٔ تیک‌ها بعد از «ری‌استارت» هم می‌ماند.
۲) ساختنِ کاربرِ بدون مجوز، بعد از ری‌استارت هم بدون مجوز می‌ماند.
۳) دیتابیسِ خیلی قدیمی (پیش از ستون مجوزها) یک‌بار پیش‌فرضِ نقش را می‌گیرد
   تا هیچ‌کس بی‌دلیل دسترسی‌اش را از دست ندهد — و فقط یک‌بار.
۴) نقش/کد/سهمیه/شناسهٔ تکرار/تغییر نام هم بعد از ری‌استارت می‌مانند.
۵) اگر دیتابیس واقعاً ننویسد، رابط پیام سبزِ دروغ نمی‌دهد (بازخوانیِ فوری).
۶) هر ذخیره یک خط در users_writes.log می‌گذارد.

اجرا:  python3 Printer/Tester/test_users_save_persists.py -v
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

import auth        # noqa: E402
import permissions as perms   # noqa: E402
import ui_bridge   # noqa: E402


class PersistCase(unittest.TestCase):
    """پایه: یک دیتابیس موقت + «ری‌استارت» = ساختِ نمونهٔ تازهٔ UserStore."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="ict-users-save-")
        self.db = os.path.join(self.folder, "ict_printer.db")
        auth.UserStore(self.db)                 # اولین بالا آمدن (ساخت + مهاجرت)
        self._add_user("ali")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    # -- کمکی‌ها -----------------------------------------------------------
    def _add_user(self, username, role="operator", permissions=("history",)):
        store = auth.UserStore(self.db)
        ok, message = store.create_user(username, "Ali1234!", role,
                                        permissions=list(permissions))
        self.assertTrue(ok, message)

    def restart(self):
        """بستن و باز کردنِ برنامه: هیچ وضعیتی از اجرای قبلی نمی‌ماند."""
        return auth.UserStore(self.db)

    def bridge(self, username="admin"):
        return ui_bridge.UsersBridge(self.restart(), current_user=username)

    def save(self, **changes):
        data = {"username": "ali", "new_username": "ali", "role": "operator",
                "code": "", "dup_quota_daily": "0", "permissions": ["history"],
                "dedup_parts": ["serial"], "current": "admin"}
        data.update(changes)
        return self.bridge().update_user(data)

    def read(self, username="ali"):
        return self.restart().get_user(username)


class TestPermissionsStick(PersistCase):
    """باگِ اصلی: مجوزها بعد از بستنِ برنامه برمی‌گشتند."""

    def test_clearing_all_permissions_survives_restart(self):
        result = self.save(permissions=[])
        self.assertTrue(result.get("ok"), result.get("message"))
        for _ in range(3):                       # سه بار بستن و باز کردن
            self.assertEqual(self.read()["permissions"], [],
                             "برداشتنِ همهٔ تیک‌ها باید ذخیره بماند")

    def test_created_user_without_permissions_stays_without(self):
        store = self.restart()
        ok, message = store.create_user("sina", "Sina1234!", "operator",
                                        permissions=[])
        self.assertTrue(ok, message)
        self.assertEqual(self.restart().get_user("sina")["permissions"], [])
        self.assertEqual(self.restart().get_user("sina")["permissions"], [])

    def test_some_permissions_still_round_trip(self):
        self.assertTrue(self.save(permissions=["history", "export_csv"]).get("ok"))
        self.assertEqual(sorted(self.read()["permissions"]),
                         ["export_csv", "history"])

    def test_legacy_database_gets_role_defaults_exactly_once(self):
        """دیتابیسِ خیلی قدیمی: یک‌بار پیش‌فرضِ نقش، تا هیچ‌کس دسترسی نده نکند."""
        path = os.path.join(self.folder, "legacy.db")
        conn = sqlite3.connect(path)
        conn.execute("""CREATE TABLE users(
                        username TEXT PRIMARY KEY,
                        role TEXT NOT NULL,
                        salt TEXT NOT NULL,
                        hash TEXT NOT NULL,
                        created_at TEXT NOT NULL)""")
        conn.execute("INSERT INTO users VALUES('admin','admin','s','h','2019-01-01')")
        conn.execute("INSERT INTO users VALUES('old','operator','s','h','2019-01-01')")
        conn.commit()
        conn.close()

        first = auth.UserStore(path)             # بالا آمدنِ اول: پرکردنِ یک‌باره
        self.assertEqual(sorted(first.get_user("old")["permissions"]),
                         sorted(perms.defaults_for("operator")))

        first.update_user("old", permissions=[])  # ادمین همه را برمی‌دارد
        self.assertEqual(auth.UserStore(path).get_user("old")["permissions"], [])
        self.assertEqual(auth.UserStore(path).get_user("old")["permissions"], [],
                         "بعد از پرکردنِ یک‌باره، دیگر هیچ‌وقت پر نمی‌شود")

    def test_seed_marker_is_written_once(self):
        store = self.restart()
        with sqlite3.connect(self.db) as conn:
            rows = conn.execute("SELECT COUNT(*) FROM user_meta WHERE key=?",
                                (auth.UserStore.PERMS_SEEDED_KEY,)).fetchone()
        self.assertEqual(rows[0], 1, "نشانگرِ پرکردنِ یک‌باره باید یکی باشد")
        self.assertIsNotNone(store.get_user("ali"))


class TestOtherFieldsStick(PersistCase):
    """بقیهٔ فیلدهای همان فرم."""

    def test_role_code_quota_and_dedup_survive_restart(self):
        result = self.save(role="quality", code="42", dup_quota_daily="7",
                           permissions=["history"], dedup_parts=["serial", "date"])
        self.assertTrue(result.get("ok"), result.get("message"))
        for _ in range(2):
            user = self.read()
            self.assertEqual(user["role"], "quality")
            self.assertEqual(user["code"], "42")
            self.assertEqual(user["dup_quota_daily"], 7)
            self.assertEqual(sorted(user["dedup_parts"]), ["date", "serial"])

    def test_turning_dedup_off_survives_restart(self):
        self.assertTrue(self.save(dedup_parts=[]).get("ok"))
        self.assertEqual(self.read()["dedup_parts"], [])
        self.assertEqual(self.read()["dedup_parts"], [])

    def test_rename_survives_restart(self):
        result = self.save(new_username="ali2")
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertIsNone(self.read("ali"))
        self.assertEqual(self.read("ali2")["username"], "ali2")

    def test_password_change_sticks(self):
        result = self.bridge().change_password(
            {"username": "ali", "password": "New1234!", "confirm": "New1234!"})
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertEqual(self.restart().verify("ali", "New1234!"), "operator")

    def test_delete_sticks(self):
        result = self.bridge().delete_user({"username": "ali"})
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertIsNone(self.read("ali"))


class TestNoSilentFailure(PersistCase):
    """اگر دیتابیس ننویسد، رابط نباید بگوید «ذخیره شد»."""

    def test_update_reports_failure_when_nothing_changed(self):
        store = self.restart()
        store.update_user = lambda *a, **k: (True, "تغییرات ذخیره شد.")   # دروغ
        bridge = ui_bridge.UsersBridge(store, current_user="admin")
        result = bridge.update_user({"username": "ali", "role": "quality",
                                     "permissions": ["history"],
                                     "dedup_parts": ["serial"],
                                     "current": "admin"})
        self.assertFalse(result.get("ok"), "نباید پیام سبز بدهد")
        self.assertIn("ذخیره نشد", result.get("message", ""))
        self.assertIn(self.db, result.get("message", ""),
                      "مسیر فایل دیتابیس باید در پیام باشد")

    def test_create_reports_failure_when_user_was_not_written(self):
        store = self.restart()
        store.create_user = lambda *a, **k: (True, "کاربر ساخته شد.")
        bridge = ui_bridge.UsersBridge(store, current_user="admin")
        result = bridge.create_user({"username": "nobody", "password": "No1234!",
                                     "role": "operator", "permissions": []})
        self.assertFalse(result.get("ok"))
        self.assertIn("ذخیره نشد", result.get("message", ""))

    def test_delete_reports_failure_when_user_is_still_there(self):
        store = self.restart()
        store.delete_user = lambda *a, **k: (True, "کاربر حذف شد.")
        bridge = ui_bridge.UsersBridge(store, current_user="admin")
        result = bridge.delete_user({"username": "ali"})
        self.assertFalse(result.get("ok"))
        self.assertIn("ذخیره نشد", result.get("message", ""))

    def test_password_reports_failure_when_new_password_does_not_work(self):
        store = self.restart()
        store.set_password = lambda *a, **k: True        # می‌گوید عوض شد، ولی نشد
        bridge = ui_bridge.UsersBridge(store, current_user="admin")
        result = bridge.change_password(
            {"username": "ali", "password": "New1234!", "confirm": "New1234!"})
        self.assertFalse(result.get("ok"))
        self.assertIn("رمز ذخیره نشد", result.get("message", ""))


class TestWriteLog(PersistCase):
    """برای پیگیریِ همین مشکل، هر ذخیره یک خط گزارش می‌گذارد."""

    def test_every_save_leaves_a_line_with_the_db_path(self):
        self.save(role="quality")
        path = os.path.join(self.folder, ui_bridge.WRITE_LOG_NAME)
        self.assertTrue(os.path.exists(path), "فایل گزارشِ ذخیره ساخته نشد")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("update_user", text)
        self.assertIn("actor=admin", text)
        self.assertIn("target=ali", text)
        self.assertIn(self.db, text)

    def test_log_failure_never_breaks_the_save(self):
        """اگر نوشتنِ گزارش ممکن نباشد (مسیرِ بد)، ذخیره نباید بشکند."""
        class Broken:
            db_path = "/این/مسیر/وجود/ندارد/x.db"

        ui_bridge._write_log_line(Broken(), "probe")     # نباید خطا بدهد
        ui_bridge._write_log_line(object(), "probe")     # حتی بدونِ db_path
        self.assertIsNotNone(self.read("ali"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
