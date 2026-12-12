# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «بخش‌های شناسهٔ تکرار PASS» — کاتالوگ، تبدیل‌ها و ذخیرهٔ هر کاربر
# Version: 1.47.0
# -------------------------------------------------------------------
"""تست ماژول ``dedup.py`` و اتصالش به دیتابیس کاربران (۱.۳۳.۰).

تصمیم صاحب پروژه: تیک‌های «سریال/تاریخ/ساعت/نام فایل» از تنظیمات عمومی برنامه
به **تنظیمات هر کاربر** منتقل شد؛ هیچ تیک = ضدتکرار خاموش برای همان کاربر.

نکته‌های ظریف که این تست‌ها قفل می‌کنند:
- ``NULL`` در دیتابیس (کاربر قدیمی) یعنی «تنظیم‌نشده» → پیش‌فرض تاریخی؛
  رشتهٔ خالی یعنی «خاموش» و این دو یکی نیستند.
- Migration ستون تازه نباید تنظیم قبلیِ تنظیمات عمومی (``kv.dedup_parts`` یا
  ``dedup_mode``) را گم کند و نباید انتخاب صریح «خاموش» را دوباره پر کند.
- بازسازی جدول برای نقش‌های تازه (CHECK) نباید ستون تازه را دور بریزد.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: F401,E402

import auth    # noqa: E402
import dedup   # noqa: E402


class DedupCatalogTest(unittest.TestCase):
    def test_catalog_order_and_labels(self):
        self.assertEqual(dedup.KEYS, ("serial", "date", "time", "filename"))
        self.assertEqual(dedup.LABELS["serial"], "سریال (Serial Number)")
        self.assertEqual(dedup.LABELS["filename"], "نام فایل")

    def test_historical_default(self):
        self.assertEqual(dedup.DEFAULT, ("serial", "date", "time"))

    def test_summary_texts(self):
        self.assertEqual(dedup.summary(["time", "date"]), "تاریخ + ساعت")
        self.assertEqual(dedup.summary([]), "خاموش")
        self.assertEqual(dedup.summary(dedup.KEYS), "همهٔ بخش‌ها")
        self.assertEqual(dedup.summary(None), "سریال + تاریخ + ساعت")


class DedupTextTest(unittest.TestCase):
    def test_normalize_sorts_and_drops_unknown(self):
        self.assertEqual(dedup.normalize(["filename", "serial", "bogus"]),
                         ("serial", "filename"))
        self.assertEqual(dedup.normalize([]), ())

    def test_parse_none_means_default_but_empty_means_off(self):
        self.assertEqual(dedup.parse(None), ("serial", "date", "time"))
        self.assertEqual(dedup.parse(""), ())          # خاموش، نه NULL
        self.assertEqual(dedup.parse("date,time"), ("date", "time"))
        self.assertEqual(dedup.parse("date;time"), ("date", "time"))   # نقطه‌ویرگول هم

    def test_serialize_roundtrip(self):
        self.assertEqual(dedup.serialize(["time", "serial"]), "serial,time")
        self.assertEqual(dedup.serialize([]), "")
        self.assertEqual(dedup.parse(dedup.serialize([])), ())

    def test_unknown_keys_are_reported(self):
        self.assertEqual(dedup.unknown(["serial", "x"]), ["x"])
        self.assertEqual(dedup.unknown(["serial"]), [])

    def test_legacy_modes(self):
        self.assertEqual(dedup.from_legacy_mode("none"), ())
        self.assertEqual(dedup.from_legacy_mode("filename"), ("filename",))
        self.assertEqual(dedup.from_legacy_mode("datetime"), ("date", "time"))
        self.assertEqual(dedup.from_legacy_mode("auto"), ("serial", "date", "time"))
        self.assertEqual(dedup.from_legacy_mode(""), ("serial", "date", "time"))


class DedupStoreTest(unittest.TestCase):
    """ذخیره‌سازی بخش‌ها روی جدول کاربران (همان دیتابیس برنامه)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_dedup_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = auth.UserStore(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_new_user_gets_historical_default(self):
        ok, _ = self.users.create_user("ali", "pass1234", "operator")
        self.assertTrue(ok)
        self.assertEqual(self.users.dedup_parts_for("ali"), ["serial", "date", "time"])
        self.assertEqual(self.users.get_user("ali")["dedup_parts"],
                         ["serial", "date", "time"])

    def test_create_user_with_own_parts(self):
        ok, _ = self.users.create_user("net1", "pass1234", "network",
                                       dedup_parts=["date", "time"])
        self.assertTrue(ok)
        self.assertEqual(self.users.dedup_parts_for("net1"), ["date", "time"])

    def test_create_user_with_no_parts_means_off(self):
        ok, _ = self.users.create_user("net2", "pass1234", "network", dedup_parts=[])
        self.assertTrue(ok)
        self.assertEqual(self.users.dedup_parts_for("net2"), [])
        # «خاموش» از «تنظیم‌نشده» جدا می‌ماند
        self.assertTrue(self.users.get_user("net2")["dedup_parts_set"])

    def test_update_parts(self):
        self.users.create_user("ali", "pass1234", "operator")
        ok, _ = self.users.update_user("ali", dedup_parts=["filename"])
        self.assertTrue(ok)
        self.assertEqual(self.users.dedup_parts_for("ali"), ["filename"])
        ok, _ = self.users.update_user("ali", dedup_parts=[])
        self.assertTrue(ok)
        self.assertEqual(self.users.dedup_parts_for("ali"), [])

    def test_update_without_parts_keeps_current_value(self):
        self.users.create_user("ali", "pass1234", "operator", dedup_parts=["time"])
        self.users.update_user("ali", code="99")          # بدون dedup_parts
        self.assertEqual(self.users.dedup_parts_for("ali"), ["time"])

    def test_unknown_part_rejected(self):
        ok, message = self.users.create_user("bad", "pass1234", "operator",
                                             dedup_parts=["bogus"])
        self.assertFalse(ok)
        self.assertIn("ناشناخته", message)
        self.users.create_user("good", "pass1234", "operator")
        ok, message = self.users.update_user("good", dedup_parts=["bogus"])
        self.assertFalse(ok)
        self.assertIn("ناشناخته", message)

    def test_unknown_user_falls_back_to_default(self):
        self.assertEqual(self.users.dedup_parts_for("ghost"), list(dedup.DEFAULT))

    def test_set_dedup_parts_helper(self):
        self.users.create_user("ali", "pass1234", "operator")
        self.assertTrue(self.users.set_dedup_parts("ali", ["serial"])[0])
        self.assertEqual(self.users.dedup_parts_for("ali"), ["serial"])

    def test_list_users_detailed_has_parts_and_summary_fields(self):
        self.users.create_user("qal", "pass1234", "quality", dedup_parts=["filename"])
        row = [u for u in self.users.list_users_detailed() if u["username"] == "qal"][0]
        self.assertEqual(row["dedup_parts"], ["filename"])
        self.assertEqual(row["dedup_parts_text"], "filename")
        self.assertTrue(row["dedup_parts_set"])


class DedupMigrationTest(unittest.TestCase):
    """دیتابیس قدیمی: ستون تازه اضافه می‌شود و تنظیم قبلی برنامه حفظ می‌ماند."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_dedup_mig_")
        self.db = os.path.join(self.tmp, "old.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _old_db(self, kv=None):
        """دیتابیس نسخهٔ ۱.۳۱ ساختگی: بدون ستون dedup_parts، با CHECK دو‌نقشی."""
        conn = sqlite3.connect(self.db)
        conn.execute("""CREATE TABLE users(
            username TEXT PRIMARY KEY,
            role TEXT NOT NULL CHECK(role IN ('admin','operator')),
            salt TEXT NOT NULL,
            hash TEXT NOT NULL,
            code TEXT NOT NULL DEFAULT '',
            permissions TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL)""")
        salt = "00" * 16
        for name, role in (("admin", "admin"), ("operator", "operator")):
            conn.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                         (name, role, salt, auth._hash("pass1234", salt), "",
                          "print,history,view_codes", "2026-12-01T10:00:00"))
        if kv is not None:
            conn.execute("CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            for key, value in kv.items():
                conn.execute("INSERT INTO kv VALUES(?,?)", (key, value))
        conn.commit()
        conn.close()

    def test_migration_adds_column_and_keeps_users(self):
        self._old_db()
        users = auth.UserStore(self.db)
        self.assertEqual(len(users.list_users()), 2)
        for name, _role in users.list_users():
            self.assertEqual(users.dedup_parts_for(name), list(dedup.DEFAULT))

    def test_old_global_setting_is_carried_to_every_user(self):
        self._old_db({"dedup_parts": "filename"})
        users = auth.UserStore(self.db)
        self.assertEqual(users.dedup_parts_for("admin"), ["filename"])
        self.assertEqual(users.dedup_parts_for("operator"), ["filename"])

    def test_old_legacy_mode_is_carried(self):
        self._old_db({"dedup_mode": "none"})
        users = auth.UserStore(self.db)
        self.assertEqual(users.dedup_parts_for("admin"), [])
        self.assertTrue(users.get_user("admin")["dedup_parts_set"])

    def test_explicit_off_survives_reopen(self):
        self._old_db({"dedup_parts": "serial,date,time"})
        users = auth.UserStore(self.db)
        users.update_user("operator", dedup_parts=[])
        again = auth.UserStore(self.db)           # برنامه دوباره باز می‌شود
        self.assertEqual(again.dedup_parts_for("operator"), [])   # دوباره پر نشود
        self.assertEqual(again.dedup_parts_for("admin"), ["serial", "date", "time"])

    def test_role_migration_keeps_new_column(self):
        """بازسازی جدول برای نقش‌های تازه نباید ستون dedup_parts را دور بریزد."""
        self._old_db({"dedup_parts": "filename"})
        users = auth.UserStore(self.db)     # این‌جا CHECK هم بازسازی می‌شود
        users.create_user("tech", "pass1234", "maintenance", dedup_parts=["time"])
        self.assertEqual(users.get_user("tech")["role"], "maintenance")
        self.assertEqual(users.dedup_parts_for("tech"), ["time"])
        self.assertEqual(users.dedup_parts_for("admin"), ["filename"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
