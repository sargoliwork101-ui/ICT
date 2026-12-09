# -*- coding: utf-8 -*-
"""
تست ماژول Writer و Core (درج و اسکیما) — database_modules/writer.py و core.py
اجرا: python -m unittest Tester.test_writer -v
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

    def test_bad_report_held_incomplete_not_inserted(self):
        """
        رفتار سالم (یافته B4): اگر ردیف خراب داشته باشد، گزارش کلاً شمرده/درج نمی‌شود؛
        به‌جایش در خروجی «گزارش‌های ناقص» نگه‌داشته می‌شود تا کاربر تصمیم بگیرد.
        سربرگ یتیم با صفر ردیف دیگر نباید بماند.
        """
        good_rows = [make_row("1", "R1", "PASS", 0.5)]
        bad_rows = [make_row("1", "R2", "PASS", 0.5)]
        del bad_rows[0]["Error"]  # ردیف خراب (کلید Error حذف شده)
        batch = [
            (make_report("good.txt", "PASS", "2025-12-03", "08:00:00", good_rows), good_rows),
            (make_report("bad.txt", "PASS", "2025-12-03", "09:00:00", bad_rows), bad_rows),
        ]
        pending = []
        inserted = self.db.insert_batch_transactions(batch, incomplete_out=pending)
        self.assertEqual(inserted, 1)  # فقط گزارش سالم
        reports = {r["filename"]: r for r in self.db.get_reports_for_api({})}
        self.assertIn("good.txt", reports)
        self.assertNotIn("bad.txt", reports)              # سربرگ یتیم نمی‌ماند
        self.assertEqual(self.db.get_reports_count({}), 1)
        self.assertEqual(len(pending), 1)                 # گزارش خراب معطل تأیید کاربر است
        item = pending[0]
        self.assertEqual(item["report_data"]["filename"], "bad.txt")
        self.assertEqual(item["total_rows"], 1)
        self.assertEqual(item["ok_rows"], 0)
        self.assertTrue(any(i["field"] == "Error" for i in item["issues"]))

    def test_mixed_bad_row_report_held_with_details(self):
        """گزارش با یک ردیف خراب و یک ردیف سالم → ردیف سالم نگه داشته می‌شود، ایراد دقیق ثبت می‌شود"""
        ok_row = make_row("1", "R1", "PASS", 0.5)
        bad_row = make_row("7", "C9", "FAIL", "ناخوانا")   # Error رشتهٔ اعداد نیست
        rows = [ok_row, bad_row]
        pending = []
        inserted = self.db.insert_batch_transactions(
            [(make_report("mix.txt", "PASS", "2025-12-03", "09:00:00", rows), rows)],
            incomplete_out=pending)
        self.assertEqual(inserted, 0)  # گزارش ناقص به‌طور خودکار ثبت نمی‌شود
        reports = {r["filename"] for r in self.db.get_reports_for_api({})}
        self.assertNotIn("mix.txt", reports)
        self.assertEqual(len(pending), 1)
        item = pending[0]
        self.assertEqual(item["ok_rows"], 1)
        self.assertEqual(len(item["rows"]), 1)            # ردیف سالم نگه داشته می‌شود
        self.assertEqual(len(item["issues"]), 1)
        issue = item["issues"][0]
        self.assertEqual(issue["step"], "7")
        self.assertEqual(issue["device"], "C9")
        self.assertEqual(issue["field"], "Error")
        self.assertEqual(issue["reason"], "عدد نیست")

    def test_all_good_with_pending_collector_inserts_normally(self):
        rows = [make_row("1", "R1", "PASS", 0.5)]
        pending = []
        inserted = self.db.insert_batch_transactions(
            [(make_report("fine.txt", "PASS", "2025-12-03", "08:00:00", rows), rows)],
            incomplete_out=pending)
        self.assertEqual(inserted, 1)
        self.assertEqual(pending, [])

    def test_empty_rows_report_held_incomplete(self):
        """گزارش بدون ردیف → شمرده/درج نمی‌شود و به لیست ناقص‌ها می‌رود"""
        pending = []
        inserted = self.db.insert_batch_transactions(
            [(make_report("empty.txt", "PASS", "2025-12-03", "08:00:00", []), [])],
            incomplete_out=pending)
        self.assertEqual(inserted, 0)
        self.assertEqual(self.db.get_reports_count({}), 0)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["total_rows"], 0)

    def test_mid_report_failure_rolls_back_header(self):
        """اگر وسط درج یک گزارش خطایی بخورد، هدرِ همان گزارش هم برمی‌گردد — سربرگ یتیم ممکن نیست"""
        import database_modules.writer as writer_module
        rows = [make_row("1", "R1", "PASS", 0.5)]
        batch = [(make_report("atomic.txt", "PASS", "2025-12-03", "09:00:00", rows), rows)]
        original = writer_module._row_to_tuple

        def boom(r, report_id):
            raise RuntimeError("شبیه‌سازی شکست در میانهٔ درج")

        writer_module._row_to_tuple = boom
        try:
            inserted = self.db.insert_batch_transactions(batch)
        finally:
            writer_module._row_to_tuple = original
        self.assertEqual(inserted, 0)
        self.assertEqual(self.db.get_reports_count({}), 0)  # هدر برگشته؛ یتیم نماند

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
