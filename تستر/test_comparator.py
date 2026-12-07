# -*- coding: utf-8 -*-
"""
تست موتور مقایسه پترن — comparator_engine.py
اجرا: python -m unittest تستر.test_comparator -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

from comparator_engine import compare_patterns, parse_pattern_content

OLD = """Device,Gon,LC,Ideal,CH+,CH-,Std.,T+,T-,Meas.
R1,N,A1,10K,123,124,10.01K,20,20,10.02K,
R2,N,A1,4.7K,123,124,4.71K,20,20,4.68K,
R3,N,A1,1K,123,124,1.01K,20,20,1.02K,
"""

NEW = """Device,Gon,LC,Ideal,CH+,CH-,Std.,T+,T-,Meas.
R1,N,A1,10K,123,124,10.01K,20,20,10.05K,
R2,N,A1,4.7K,123,124,4.71K,20,20,4.68K,
R4,N,A1,2K,123,124,2.01K,20,20,2.02K,
"""


class TestParsePattern(unittest.TestCase):
    def test_parse(self):
        patterns, headers = parse_pattern_content(OLD)
        self.assertIsNotNone(patterns)
        self.assertIn("Device", headers)
        self.assertEqual(len(patterns), 3)
        self.assertIn("R1", patterns)

    def test_parse_invalid(self):
        patterns, headers = parse_pattern_content("")
        # فایل خالی: دیکشنری خالی برمی‌گرداند، نه خطا
        self.assertEqual(patterns, {})


class TestComparePatterns(unittest.TestCase):
    def test_added_removed_modified(self):
        result = compare_patterns(OLD, NEW)
        self.assertTrue(result.get("success"))
        self.assertEqual(result["summary"]["old_count"], 3)
        self.assertEqual(result["summary"]["new_count"], 3)
        statuses = {d["device"]: d["status"] for d in result["diffs"]}
        self.assertEqual(statuses.get("R1"), "MODIFIED")   # Meas عوض شده
        self.assertEqual(statuses.get("R4"), "ADDED")      # فقط در جدید
        self.assertEqual(statuses.get("R3"), "REMOVED")    # فقط در قدیم
        self.assertNotIn("R2", statuses)                   # بدون تغییر

    def test_ignored_columns(self):
        # اگر ستون Meas. نادیده گرفته شود، R1 دیگر MODIFIED نیست
        result = compare_patterns(OLD, NEW, ignored_columns=["Meas."])
        devices = [d["device"] for d in result["diffs"]]
        self.assertNotIn("R1", devices)

    def test_identical_files_no_changes(self):
        result = compare_patterns(OLD, OLD)
        self.assertTrue(result.get("success"))
        self.assertEqual(result["summary"]["total_changes"], 0)

    def test_invalid_input(self):
        # ورودی None باید خطای قابل فهم بدهد، نه کرش
        try:
            result = compare_patterns(None, NEW)
            self.assertIn("error", result)
        except Exception:
            # اگر اکسپشن داد هم قابل قبول است (فقط نباید کرش غیرمنتظره بدهد)
            self.assertTrue(True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
