# -*- coding: utf-8 -*-
"""
تست ماژول Writer و Core (درج و اسکیما) — database_modules/writer.py و core.py
اجرا: python -m unittest تستر.test_writer -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, make_row, make_report


class TestInsertBatch(unittest.TestCase):
    def setUp(self):
        self.db = make_temp_db()

    def test_empty_batch_returns_zero(self):
        self.assertEqual(self.db.insert_batch_transactions([]), 0)
        self.assertEqual(self.db.insert_batch_transactions(None), 0)

    def test_insert_and_row_values(self):
        rows = [make_row("1", "R1", "FAIL", 15.0)]
        batch = [(make_report("x.txt", "FAIL", "2025-12-03", "08:00:00", rows), rows)]
        self.assertEqual(self.db.insert_batch_transactions(batch), 1)
        reports = self.db.get_reports_for_api({})
        self.assertEqual(reports[0]["count"], 1)  # یک ردیف FAIL → count = 1
        details = self.db.get_tests_for_report(reports[0]["id"])
        self.assertEqual(details[0]["error_pct"], 15.0)

    def test_duplicate_report_ignored(self):
        rows = [make_row("1", "R1", "PASS", 0.5)]
        batch = [(make_report("dup.txt", "PASS", "2025-12-03", "08:00:00", rows), rows)]
        self.assertEqual(self.db.insert_batch_transactions(batch), 1)
        self.assertEqual(self.db.insert_batch_transactions(batch), 0)
        self.assertEqual(self.db.get_reports_count({}), 1)

    def test_bad_report_does_not_break_batch(self):
        """
        رفتار فعلی کد (باگ شناخته‌شده در writer.py):
        INSERT گزارش و شمارش inserted_count قبل از ساخت row_batch انجام می‌شود؛
        اگر ردیف خراب باشد، اکسپشن گرفته می‌شود ولی سربرگ گزارش از قبل
        درج و شمارش شده باقی می‌ماند (سربرگ یتیم با صفر ردیف).

        این تست رفتار فعلی را ثبت می‌کند. وقتی کد اصلی اصلاح شد
        (row_batch قبل از درج ساخته و اکسپشن کل گزارش را رد کند)،
        این تست را به انتظار سالم برگردانید: inserted == 1.
        """
        good_rows = [make_row("1", "R1", "PASS", 0.5)]
        bad_rows = [make_row("1", "R2", "PASS", 0.5)]
        del bad_rows[0]["Error"]  # ردیف خراب (کلید Error حذف شده)
        batch = [
            (make_report("good.txt", "PASS", "2025-12-03", "08:00:00", good_rows), good_rows),
            (make_report("bad.txt", "PASS", "2025-12-03", "09:00:00", bad_rows), bad_rows),
        ]
        inserted = self.db.insert_batch_transactions(batch)
        self.assertEqual(inserted, 2)  # باگ: گزارش خراب هم شمرده می‌شود
        reports = {r["filename"]: r for r in self.db.get_reports_for_api({})}
        self.assertEqual(len(self.db.get_tests_for_report(reports["good.txt"]["id"])), 1)
        self.assertEqual(self.db.get_tests_for_report(reports["bad.txt"]["id"]), [])  # سربرگ یتیم

    def test_clear_all(self):
        rows = [make_row("1", "R1", "PASS", 0.5)]
        batch = [(make_report("x.txt", "PASS", "2025-12-03", "08:00:00", rows), rows)]
        self.db.insert_batch_transactions(batch)
        self.db.clear_all()
        self.assertEqual(self.db.get_reports_count({}), 0)


class TestSchema(unittest.TestCase):
    def test_tables_exist(self):
        db = make_temp_db()
        with db.get_connection() as conn:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("reports", tables)
        self.assertIn("test_rows", tables)
        self.assertIn("app_config", tables)

    def test_indexes_exist(self):
        db = make_temp_db()
        with db.get_connection() as conn:
            indexes = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'")}
        for idx in ("idx_reps_dt", "idx_reps_fname", "idx_reps_status",
                    "idx_rows_res", "idx_rows_dev", "idx_rows_type"):
            self.assertIn(idx, indexes)

    def test_init_db_idempotent(self):
        # اجرای مجدد init_db نباید خطا بدهد (migrationها idempotent هستند)
        db = make_temp_db()
        db.init_db()
        db.init_db()

    def test_unique_constraint_on_report(self):
        db = make_temp_db()
        rows = [make_row("1", "R1", "PASS", 0.5)]
        batch = [(make_report("u.txt", "PASS", "2025-12-03", "08:00:00", rows), rows)]
        db.insert_batch_transactions(batch)
        with db.get_connection() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM reports WHERE filename='u.txt'").fetchone()[0]
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
