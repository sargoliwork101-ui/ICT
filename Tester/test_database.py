# -*- coding: utf-8 -*-
"""
تست دیتابیس — database_manager + database_modules
اجرا: python -m unittest Tester.test_database -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, SAMPLE_REPORT_PASS, SAMPLE_REPORT_FAIL


def _report_dict(filename, status, date, time, rows):
    return {
        "filename": filename,
        "filepath": f"/tmp/{filename}",
        "date": date,
        "time": time,
        "status": status,
        "rows": rows,
    }


def _row(step, device, result, error="0.5", meas="10.02K"):
    return {
        "Step": step, "Board": "B1", "Type": "R", "Device": device,
        "Ideal": "10K", "Ideal_Val": 10000.0,
        "CH_Plus": "123", "CH_Minus": "124", "LC": "A1",
        "STD": "20", "STD_Val": 20.0,
        "T_Plus": "20", "T_Plus_Val": 20.0,
        "T_Minus": "20", "T_Minus_Val": 20.0,
        "Meas": meas, "Meas_Val": 10020.0,
        "Error": error, "Result": result,
    }


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.db = make_temp_db()

    def test_insert_and_stats(self):
        batch = [
            (_report_dict("a.txt", "PASS", "2025-12-01", "10:00:00",
                          [_row("1", "R1", "PASS"), _row("2", "R2", "PASS")]), None),
            (_report_dict("b.txt", "FAIL", "2025-12-01", "11:00:00",
                          [_row("1", "R1", "FAIL", "20.0"), _row("2", "R2", "PASS")]), None),
        ]
        # writer انتظار دارد (report_data, rows) باشد
        batch = [(r, r["rows"]) for r, _ in batch]
        inserted = self.db.insert_batch_transactions(batch)
        self.assertEqual(inserted, 2)

        stats = self.db.get_dashboard_stats({})
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["passed"], 1)
        self.assertEqual(stats["failed"], 1)

    def test_duplicate_not_inserted(self):
        batch = [(_report_dict("a.txt", "PASS", "2025-12-01", "10:00:00",
                               [_row("1", "R1", "PASS")]),
                  [_row("1", "R1", "PASS")])]
        self.assertEqual(self.db.insert_batch_transactions(batch), 1)
        # درج دوباره همان فایل نباید اضافه شود
        self.assertEqual(self.db.insert_batch_transactions(batch), 0)

    def test_config_roundtrip(self):
        self.db.set_config("last_path", "/tmp/some/path")
        self.assertEqual(self.db.get_config("last_path"), "/tmp/some/path")
        self.assertIsNone(self.db.get_config("nonexistent_key"))

    def test_reports_and_details(self):
        rows = [_row("1", "R1", "PASS"), _row("2", "R2", "FAIL", "15.0")]
        batch = [(_report_dict("a.txt", "FAIL", "2025-12-01", "10:00:00", rows), rows)]
        self.db.insert_batch_transactions(batch)

        count = self.db.get_reports_count({})
        self.assertEqual(count, 1)

        reports = self.db.get_reports_for_api({}, limit=10, offset=0)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["filename"], "a.txt")

        details = self.db.get_tests_for_report(reports[0]["id"])
        self.assertEqual(len(details), 2)

    def test_filter_by_status(self):
        batch = [
            (_report_dict("a.txt", "PASS", "2025-12-01", "10:00:00", [_row("1", "R1", "PASS")]),
             [_row("1", "R1", "PASS")]),
            (_report_dict("b.txt", "FAIL", "2025-12-01", "11:00:00", [_row("1", "R1", "FAIL")]),
             [_row("1", "R1", "FAIL")]),
        ]
        self.db.insert_batch_transactions(batch)
        self.assertEqual(self.db.get_reports_count({"status": "PASS"}), 1)
        self.assertEqual(self.db.get_reports_count({"status": "FAIL"}), 1)

    def test_clear_all(self):
        batch = [(_report_dict("a.txt", "PASS", "2025-12-01", "10:00:00", [_row("1", "R1", "PASS")]),
                  [_row("1", "R1", "PASS")])]
        self.db.insert_batch_transactions(batch)
        self.db.clear_all()
        self.assertEqual(self.db.get_reports_count({}), 0)

    def test_charts_empty_db(self):
        # روی دیتابیس خالی، نمودارها نباید کرش کنند
        self.assertEqual(self.db.get_top_failures({}), [])
        self.assertEqual(self.db.get_fail_by_type({}), [])
        self.assertEqual(self.db.get_daily_trend({}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
