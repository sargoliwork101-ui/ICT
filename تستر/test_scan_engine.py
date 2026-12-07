# -*- coding: utf-8 -*-
"""
تست موتور اسکن — scan_engine.py
اجرا: python -m unittest تستر.test_scan_engine -v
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
