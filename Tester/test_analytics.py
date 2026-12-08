# -*- coding: utf-8 -*-
"""
تست ماژول Analytics (نمودارها و آمار داشبورد) — database_modules/analytics.py
اجرا: python -m unittest Tester.test_analytics -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, seed_analytics_db, make_report, make_row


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
        self.assertEqual(result["labels"], [">50%", "20-50%", "10-20%", "5-10%", "2-5%", "0-2%"])
        self.assertIsInstance(result["datasets"], list)
        total = sum(sum(ds["data"]) for ds in result["datasets"])
        self.assertEqual(total, 3)  # سه ردیف FAIL

    def test_date_fail_counts(self):
        result = self.db.get_date_fail_counts({})
        self.assertEqual(result, [{"date": "2025-12-01", "count": 1}])

    def test_date_fail_counts_returns_top_10(self):
        db = make_temp_db()
        batch = []
        for i in range(12):
            day = f"2025-11-{i + 1:02d}"
            rows = [make_row(str(j + 1), f"R{j + 1}", "FAIL", 1.0, rtype="R")
                    for j in range(i + 1)]
            batch.append((make_report(f"D{i + 1}.txt", "FAIL", day, "10:00:00", rows), rows))
        db.insert_batch_transactions(batch)
        result = db.get_date_fail_counts({})
        self.assertEqual(len(result), 10, "باید ۱۰ روز دارای بیشترین خرابی برگردد")
        counts = [r["count"] for r in result]
        self.assertEqual(counts, sorted(counts, reverse=True), "ترتیب باید نزولی باشد")
        days = [r["date"] for r in result]
        self.assertNotIn("2025-11-01", days, "دو روز با کمترین خرابی باید حذف شوند")
        self.assertNotIn("2025-11-02", days, "دو روز با کمترین خرابی باید حذف شوند")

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
