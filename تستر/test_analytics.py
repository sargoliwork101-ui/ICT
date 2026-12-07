# -*- coding: utf-8 -*-
"""
تست ماژول Analytics (نمودارها و آمار داشبورد) — database_modules/analytics.py
اجرا: python -m unittest تستر.test_analytics -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, seed_analytics_db


class TestDashboardStats(unittest.TestCase):
    def setUp(self):
        self.db = seed_analytics_db()

    def test_totals(self):
        stats = self.db.get_dashboard_stats({})
        self.assertEqual(stats, {"total": 2, "passed": 1, "failed": 1})

    def test_filter_status(self):
        self.assertEqual(self.db.get_dashboard_stats({"status": "FAIL"})["total"], 1)
        self.assertEqual(self.db.get_dashboard_stats({"status": "PASS"})["total"], 1)


class TestChartQueries(unittest.TestCase):
    def setUp(self):
        self.db = seed_analytics_db()

    def test_top_failures(self):
        result = self.db.get_top_failures({})
        devices = {r["device"] for r in result}
        self.assertEqual(devices, {"R1", "C1", "L1"})
        for r in result:
            self.assertEqual(r["count"], 1)

    def test_fail_by_type(self):
        result = self.db.get_fail_by_type({})
        self.assertEqual({r["type"] for r in result}, {"R", "C", "L"})

    def test_error_dist_structure(self):
        result = self.db.get_error_dist({})
        self.assertEqual(result["labels"], ["0-2%", "2-5%", "5-10%", "10-20%", "20-50%", ">50%"])
        self.assertIsInstance(result["datasets"], list)
        total = sum(sum(ds["data"]) for ds in result["datasets"])
        self.assertEqual(total, 3)  # سه ردیف FAIL

    def test_date_fail_counts(self):
        result = self.db.get_date_fail_counts({})
        self.assertEqual(result, [{"date": "2025-12-01", "count": 1}])

    def test_daily_trend(self):
        result = self.db.get_daily_trend({})
        by_date = {r["date"]: r for r in result}
        self.assertEqual(by_date["2025-12-01"]["fail"], 1)
        self.assertEqual(by_date["2025-12-02"]["pass"], 1)

    def test_error_breakdown(self):
        result = self.db.get_error_breakdown({}, "5-10%")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["type"], "C")
        self.assertEqual(result[0]["count"], 1)
        self.assertEqual(result[0]["top_devices"][0]["device"], "C1")

    def test_error_breakdown_unknown_bin_returns_all(self):
        # bin ناشناخته → محدوده پیش‌فرض (0..999999) → همه FAILها
        result = self.db.get_error_breakdown({}, "bin-نامعتبر")
        total = sum(r["count"] for r in result)
        self.assertEqual(total, 3)

    def test_pin_stats(self):
        result = self.db.get_pin_stats({})
        self.assertTrue(result)
        # پین 123 در دو گزارش FAIL مختلف دیده می‌شود
        self.assertEqual(result[0]["pin"], "123")
        self.assertEqual(result[0]["count"], 2)

    def test_pin_daily_trend(self):
        result = self.db.get_pin_daily_trend({}, "123")
        self.assertEqual([r["date"] for r in result], ["2025-12-01", "2025-12-02"])

    def test_pin_daily_trend_unknown_pin(self):
        self.assertEqual(self.db.get_pin_daily_trend({}, "999"), [])

    def test_empty_db(self):
        db = make_temp_db()
        self.assertEqual(db.get_top_failures({}), [])
        self.assertEqual(db.get_fail_by_type({}), [])
        self.assertEqual(db.get_date_fail_counts({}), [])
        self.assertEqual(db.get_daily_trend({}), [])
        self.assertEqual(db.get_pin_stats({}), [])
        self.assertEqual(db.get_error_breakdown({}, "0-2%"), [])
        empty_dist = db.get_error_dist({})
        self.assertEqual(empty_dist["datasets"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
