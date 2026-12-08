# -*- coding: utf-8 -*-
"""
تست بهینه‌ساز آماری — database_modules/optimizer.py
اجرا: python -m unittest Tester.test_optimizer -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db


def _row(device, step, meas_val):
    return {
        "Step": step, "Board": "B1", "Type": "R", "Device": device,
        "Ideal": "10K", "Ideal_Val": 10000.0,
        "CH_Plus": "123", "CH_Minus": "124", "LC": "A1",
        "STD": "20", "STD_Val": 20.0,
        "T_Plus": "20", "T_Plus_Val": 20.0,
        "T_Minus": "20", "T_Minus_Val": 20.0,
        "Meas": str(meas_val), "Meas_Val": float(meas_val),
        "Error": "0.5", "Result": "PASS",
    }


def _report(filename, date, time, rows):
    return {
        "filename": filename, "filepath": f"/tmp/{filename}",
        "date": date, "time": time, "status": "PASS", "rows": rows,
    }


class TestOptimizerMath(unittest.TestCase):
    """تست توابع ریاضی خالص بهینه‌ساز (بدون دیتابیس)."""

    def setUp(self):
        self.db = make_temp_db()

    def test_parse_ict_value(self):
        self.assertAlmostEqual(self.db._parse_ict_value("4.7u"), 4.7e-6)
        self.assertAlmostEqual(self.db._parse_ict_value("10K"), 10000.0)
        self.assertAlmostEqual(self.db._parse_ict_value("10"), 10.0)
        self.assertEqual(self.db._parse_ict_value(""), 0.0)

    def test_tukey_biweight(self):
        # داده بدون پرت: میانگین مقاوم نزدیک میانگین ساده است
        data = [10.0, 10.1, 9.9, 10.05, 9.95, 10.0]
        result = self.db._calculate_tukey_biweight(data)
        self.assertAlmostEqual(result, 10.0, delta=0.2)

    def test_tukey_with_outlier(self):
        # یک داده پرت بزرگ نباید نتیجه را خیلی منحرف کند
        data = [10.0, 10.1, 9.9, 10.05, 9.95, 1000.0]
        result = self.db._calculate_tukey_biweight(data)
        self.assertLess(result, 20.0)

    def test_calculate_stats_optimized(self):
        data = [10000.0 + i * 10 for i in range(20)]
        stats = self.db._calculate_stats_optimized(data, sigma_target=4.0, nominal_val=10000.0)
        self.assertIsNotNone(stats)
        self.assertIn("avg", stats)
        self.assertIn("std", stats)
        self.assertIn("cpk_tp", stats)
        self.assertIn("cpk_tm", stats)
        # حدود پیشنهادی باید حداقل 0.5 درصد باشد (کف کد)
        self.assertGreaterEqual(stats["cpk_tp"], 0.5)
        self.assertGreaterEqual(stats["cpk_tm"], 0.5)

    def test_calculate_stats_too_few_points(self):
        self.assertIsNone(self.db._calculate_stats_optimized([1.0], 4.0))


class TestOptimizerData(unittest.TestCase):
    """تست get_optimization_data روی دیتابیس نمونه."""

    def setUp(self):
        self.db = make_temp_db()
        # ۱۰ گزارش PASS برای یک Device/Step
        batch = []
        for i in range(10):
            rows = [_row("R1", "1", 10000 + i * 5)]
            batch.append((_report(f"r{i}.txt", "2025-12-01", f"10:{i:02d}:00", rows), rows))
        self.db.insert_batch_transactions(batch)

    def test_get_optimization_data(self):
        results = self.db.get_optimization_data({})
        self.assertIsInstance(results, list)
        self.assertGreaterEqual(len(results), 1)
        first = results[0]
        self.assertIn("device", first)
        self.assertIn("avg", first)
        self.assertIn("status", first)

    def test_get_optimization_data_empty(self):
        empty_db = make_temp_db()
        results = empty_db.get_optimization_data({})
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
