# -*- coding: utf-8 -*-
"""
تست موتور اسکن — scan_engine.py
اجرا: python -m unittest Tester.test_scan_engine -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, write_sample_report, SAMPLE_REPORT_PASS

import scan_engine


class TestScanStatus(unittest.TestCase):
    def test_get_scan_status_shape(self):
        status = scan_engine.get_scan_status()
        for key in ("is_scanning", "total_files", "processed_files", "new_files", "message"):
            self.assertIn(key, status)

    def test_write_buffer_empty(self):
        db = make_temp_db()
        self.assertEqual(scan_engine.write_buffer_to_db([], db), 0)

    def test_write_buffer_inserts(self):
        db = make_temp_db()
        rows = [{
            "Step": "1", "Board": "B1", "Type": "R", "Device": "R1",
            "Ideal": "10K", "Ideal_Val": 10000.0,
            "CH_Plus": "123", "CH_Minus": "124", "LC": "A1",
            "STD": "20", "STD_Val": 20.0,
            "T_Plus": "20", "T_Plus_Val": 20.0,
            "T_Minus": "20", "T_Minus_Val": 20.0,
            "Meas": "10.02K", "Meas_Val": 10020.0,
            "Error": "0.2", "Result": "PASS",
        }]
        report = {
            "filename": "a.txt", "filepath": "/tmp/a.txt",
            "date": "2025-12-01", "time": "10:00:00", "status": "PASS", "rows": rows,
        }
        count = scan_engine.write_buffer_to_db([(report, rows)], db)
        self.assertEqual(count, 1)


class TestParseAndStorePipeline(unittest.TestCase):
    """
    شبیه‌سازی کاری که کارگرهای اسکن انجام می‌دهند (بدون multiprocessing):
    parse_ict_file روی فایل‌های نمونه ← write_buffer_to_db ← دیتابیس.
    اسکن واقعی با multiprocessing در این محیط قابل اجرا نیست (Manager قفل می‌شود)؛
    بنابراین خط لوله را مستقیم و قطعی تست می‌کنیم. روی ویندوز باید با پوشه واقعی هم تست شود.
    """

    def test_full_pipeline_from_sample_files(self):
        from file_parser import parse_ict_file
        sample_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")
        db = make_temp_db()

        buffer = []
        for name in ("sample_report.txt", "sample_report_fail.txt"):
            report = parse_ict_file(os.path.join(sample_dir, name))
            self.assertIsNotNone(report)
            buffer.append((report, report["rows"]))

        inserted = scan_engine.write_buffer_to_db(buffer, db)
        self.assertEqual(inserted, 2)

        stats = db.get_dashboard_stats({})
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["passed"], 1)
        self.assertEqual(stats["failed"], 1)

        details = db.get_tests_for_report(
            db.get_reports_for_api({"filename": "sample_report_fail"})[0]["id"])
        self.assertEqual(len(details), 3)


class TestOrchestrateScanEmpty(unittest.TestCase):
    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            # پوشه خالی: اسکن باید بدون کرش تمام شود
            scan_engine.orchestrate_scan([tmp])
            status = scan_engine.get_scan_status()
            self.assertEqual(status["total_files"], 0)
            self.assertIn("هیچ فایلی", status["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
