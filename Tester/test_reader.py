# -*- coding: utf-8 -*-
"""
تست ماژول Reader (فیلترها و کوئری‌ها) — database_modules/reader.py
اجرا: python -m unittest Tester.test_reader -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import seed_analytics_db


class TestFilters(unittest.TestCase):
    def setUp(self):
        self.db = seed_analytics_db()

    def test_no_filters(self):
        self.assertEqual(self.db.get_reports_count({}), 2)

    def test_status_filter(self):
        self.assertEqual(self.db.get_reports_count({"status": "PASS"}), 1)
        self.assertEqual(self.db.get_reports_count({"status": "FAIL"}), 1)

    def test_filename_like(self):
        self.assertEqual(self.db.get_reports_count({"filename": "A.txt"}), 1)
        self.assertEqual(self.db.get_reports_count({"filename": "a"}), 1)   # LIKE, case-insensitive
        self.assertEqual(self.db.get_reports_count({"filename": "zz"}), 0)

    def test_date_from(self):
        self.assertEqual(self.db.get_reports_count({"date_from": "2025-12-02"}), 1)
        self.assertEqual(self.db.get_reports_count({"date_from": "2025-12-01"}), 2)

    def test_date_to(self):
        self.assertEqual(self.db.get_reports_count({"date_to": "2025-12-01"}), 1)

    def test_date_range(self):
        self.assertEqual(self.db.get_reports_count(
            {"date_from": "2025-11-01", "date_to": "2025-12-31"}), 2)
        self.assertEqual(self.db.get_reports_count(
            {"date_from": "2025-12-15", "date_to": "2025-12-31"}), 0)

    def test_result_filter(self):
        self.assertEqual(self.db.get_reports_count({"result": "FAIL"}), 2)
        self.assertEqual(self.db.get_reports_count({"result": "PASS"}), 2)

    def test_device_filter(self):
        self.assertEqual(self.db.get_reports_count({"device": "R1"}), 2)
        self.assertEqual(self.db.get_reports_count({"device": "L1"}), 1)

    def test_error_numeric_comparison(self):
        # '>5' یعنی فقط ردیف‌هایی با خطای بیشتر از ۵٪ → هر دو گزارش (A: C1, B: L1)
        self.assertEqual(self.db.get_reports_count({"error": ">5"}), 2)
        self.assertEqual(self.db.get_reports_count({"error": ">50"}), 0)
        self.assertEqual(self.db.get_reports_count({"error": "<2"}), 2)

    def test_type_filter(self):
        self.assertEqual(self.db.get_reports_count({"type": "R"}), 2)
        self.assertEqual(self.db.get_reports_count({"type": "C"}), 1)

    def test_step_filter(self):
        self.assertEqual(self.db.get_reports_count({"step": "2"}), 2)   # هر دو گزارش استپ ۲ دارند
        self.assertEqual(self.db.get_reports_count({"step": "3"}), 1)


class TestSmartCondition(unittest.TestCase):
    def setUp(self):
        self.db = seed_analytics_db()

    def test_numeric_equal_tolerance(self):
        sql, params = self.db._generate_smart_condition("=10", "t.meas", "t.meas_val")
        self.assertIn("BETWEEN", sql)
        self.assertEqual(params, [9.8, 10.2])

    def test_numeric_equal_zero(self):
        sql, params = self.db._generate_smart_condition("=0", "t.meas", "t.meas_val")
        self.assertIn("= 0", sql)
        self.assertEqual(params, [])

    def test_numeric_comparison(self):
        sql, params = self.db._generate_smart_condition(">5", "t.error", "t.error_pct")
        self.assertIn("> ?", sql)
        self.assertEqual(params, [5.0])

    def test_text_like(self):
        sql, params = self.db._generate_smart_condition("R1", "r.filename", None)
        self.assertIn("LIKE", sql)
        self.assertEqual(params, ["%R1%"])

    def test_text_exact(self):
        sql, params = self.db._generate_smart_condition("=PASS", "r.status", None)
        self.assertIn("UPPER(r.status) = ?", sql)
        self.assertEqual(params, ["PASS"])

    def test_or_condition(self):
        sql, params = self.db._generate_smart_condition("R1 OR L1", "t.device", None)
        self.assertIn("OR", sql)
        self.assertEqual(len(params), 2)

    def test_empty_input(self):
        sql, params = self.db._generate_smart_condition("", "t.device", None)
        self.assertIsNone(sql)
        self.assertEqual(params, [])


class TestPaginationAndSort(unittest.TestCase):
    def setUp(self):
        self.db = seed_analytics_db()

    def test_limit_offset(self):
        page1 = self.db.get_reports_for_api({}, limit=1, offset=0)
        page2 = self.db.get_reports_for_api({}, limit=1, offset=1)
        self.assertEqual(len(page1), 1)
        self.assertEqual(len(page2), 1)
        self.assertNotEqual(page1[0]["id"], page2[0]["id"])

    def test_sort_by_filename(self):
        rows = self.db.get_reports_for_api({}, sort_col="filename", sort_order="asc")
        self.assertEqual([r["filename"] for r in rows], ["A.txt", "B.txt"])
        rows = self.db.get_reports_for_api({}, sort_col="filename", sort_order="desc")
        self.assertEqual([r["filename"] for r in rows], ["B.txt", "A.txt"])

    def test_details(self):
        rows = self.db.get_reports_for_api({"filename": "A"})
        details = self.db.get_tests_for_report(rows[0]["id"])
        self.assertEqual([d["device"] for d in details], ["R1", "C1", "R2"])

    def test_rows_generator_yields_and_closes(self):
        # A20 (27.23): خروجی CSV باید از ژنراتوری استفاده کند که اتصال را می‌بندد
        rows = list(self.db.get_reports_rows({}))
        self.assertEqual(len(rows), 2)
        self.assertIn("filename", rows[0].keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
