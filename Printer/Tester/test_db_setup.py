# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ساخت خودکار دیتابیس در اولین اجرا — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""۱.۴۷.۰ (درخواست صاحب پروژه): «برنامه اولین بار که نصب می‌شه خودش دیتابیسشو
می‌سازه؟ اگر نمی‌سازه باید اولین بار بسازه و اگر داشت همونو استفاده کنه.»

قرارداد `Code/db_setup.py`:

  ۱) اگر فایل دیتابیس نباشد ← ساخته می‌شود و همهٔ جدول‌ها موجودند (`created=True`).
  ۲) اگر فایل باشد ← همان استفاده می‌شود و **هیچ** ردیفی پاک نمی‌شود (`created=False`).
  ۳) کاربران پیش‌فرض (admin/operator) فقط در دیتابیسِ خالی ساخته می‌شوند.
  ۴) پوشهٔ والد اگر نباشد ساخته می‌شود.
  ۵) هرگز خطا پرتاب نمی‌کند؛ فقط `ok=False` با پیام فارسی.
"""
import os
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import auth        # noqa: E402
import config      # noqa: E402
import db_setup    # noqa: E402
import storage     # noqa: E402

REQUIRED = ("events", "printed_ids", "kv", "users", "account_events")


class DbSetupBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "ict_printer.db")

    def tearDown(self):
        self.tmp.cleanup()


class TestFirstRun(DbSetupBase):
    def test_first_run_creates_a_working_database(self):
        self.assertFalse(os.path.isfile(self.db))
        info = db_setup.ensure_database(self.db)
        self.assertTrue(info["ok"], info.get("message"))
        self.assertTrue(info["created"])
        self.assertTrue(os.path.isfile(self.db))
        for name in REQUIRED:
            self.assertIn(name, info["tables"])
        self.assertIn("printed_ids", db_setup.tables_in(self.db))
        self.assertEqual(info["message"], "دیتابیس تازه ساخته شد — از همین حالا آمادهٔ کار است.")

    def test_first_run_creates_the_default_users(self):
        info = db_setup.ensure_database(self.db)
        self.assertEqual(info["users"], 2)
        store = auth.UserStore(self.db)
        names = sorted(store.list_users(), key=lambda row: row[0])
        self.assertEqual([row[0] for row in names], ["admin", "operator"])

    def test_first_run_starts_with_default_period(self):
        info = db_setup.ensure_database(self.db)
        self.assertEqual(info["period_days"], storage.DEFAULT_PERIOD)
        self.assertEqual(storage.PrintHistory(self.db).period_days(), 1)

    def test_missing_parent_folder_is_created(self):
        nested = os.path.join(self.tmp.name, "a", "b", "c", "ict.db")
        info = db_setup.ensure_database(nested)
        self.assertTrue(info["ok"], info.get("message"))
        self.assertTrue(info["created"])
        self.assertTrue(os.path.isdir(os.path.dirname(nested)))
        self.assertEqual(info["folder"], os.path.dirname(nested))

    def test_the_new_database_is_usable_right_away(self):
        db_setup.ensure_database(self.db)
        history = storage.PrintHistory(self.db)
        history.record_printed("U1", "a.txt", "PASS", "POSTEK", user="admin")
        self.assertTrue(history.is_printed("U1"))
        self.assertEqual(history.stats()["pass_printed"], 1)


class TestReuse(DbSetupBase):
    def test_second_run_reuses_the_file(self):
        db_setup.ensure_database(self.db)
        info = db_setup.ensure_database(self.db)
        self.assertTrue(info["ok"], info.get("message"))
        self.assertFalse(info["created"])
        self.assertIn("همان استفاده می‌شود", info["message"])
        self.assertEqual(info["users"], 2)   # کاربر پیش‌فرض دوباره ساخته نشد

    def test_existing_rows_survive(self):
        db_setup.ensure_database(self.db)
        history = storage.PrintHistory(self.db)
        history.record_printed("U1", "a.txt", "PASS", "POSTEK", user="admin")
        history.set_period_days(7)
        info = db_setup.ensure_database(self.db)
        self.assertFalse(info["created"])
        self.assertEqual(info["period_days"], 7)
        self.assertEqual(len(history.history()), 1)

    def test_a_hand_made_user_is_not_duplicated(self):
        auth.UserStore(self.db)
        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                            permissions=["print"])
        info = db_setup.ensure_database(self.db)
        self.assertTrue(info["ok"], info.get("message"))
        self.assertEqual(info["users"], 3)

    def test_broken_file_is_reported_not_raised(self):
        with open(self.db, "wb") as fh:
            fh.write(b"this is not a database")
        info = db_setup.ensure_database(self.db)
        self.assertFalse(info["ok"])
        self.assertTrue(info["message"])
        self.assertFalse(info["created"])


class TestPathFromConfig(unittest.TestCase):
    def test_default_path_comes_from_config(self):
        self.assertTrue(config.DB_PATH.endswith("ict_printer.db"))
        self.assertIn("ICTPrinter", config.DB_PATH)


class TestNoWipe(unittest.TestCase):
    def test_module_never_drops_or_deletes(self):
        src = open(os.path.join(CODE_DIR, "db_setup.py"), encoding="utf-8").read().upper()
        for banned in ("DROP TABLE", "DELETE FROM", "OS.REMOVE", "OS.UNLINK",
                       "TRUNCATE"):
            self.assertNotIn(banned, src, f"{banned} نباید در ساخت دیتابیس باشد")

    def test_tables_are_created_if_not_exists(self):
        src = open(os.path.join(CODE_DIR, "db_setup.py"), encoding="utf-8").read()
        self.assertIn("IF NOT EXISTS", open(os.path.join(CODE_DIR, "storage.py"),
                                            encoding="utf-8").read())
        self.assertIn("IF NOT EXISTS", open(os.path.join(CODE_DIR, "auth.py"),
                                            encoding="utf-8").read())
        for line in src.splitlines():
            if line.startswith("CREATE TABLE"):
                self.fail("ساخت جدول باید فقط در storage/auth باشد")


class TestJsonSafety(DbSetupBase):
    def test_report_is_json_safe(self):
        import json
        info = db_setup.ensure_database(self.db)
        json.dumps(info, ensure_ascii=False)
        self.assertIsInstance(info["tables"], list)


if __name__ == "__main__":
    unittest.main()
