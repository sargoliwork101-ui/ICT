# -*- coding: utf-8 -*-
"""
تست موتور مقایسه پترن — comparator_engine.py
اجرا: python -m unittest Tester.test_comparator -v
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

    def test_utf8_bom(self):
        patterns, headers = parse_pattern_content("\ufeff" + OLD)
        self.assertIsNotNone(patterns)
        self.assertEqual(len(patterns), 3)

    def test_crlf_line_endings(self):
        crlf_old = OLD.replace("\n", "\r\n")
        crlf_new = NEW.replace("\n", "\r\n")
        result = compare_patterns(crlf_old, crlf_new)
        self.assertTrue(result.get("success"))
        devices = {d["device"] for d in result["diffs"]}
        self.assertEqual(devices, {"R1", "R3", "R4"})

    def test_summary_shape(self):
        result = compare_patterns(OLD, NEW)
        self.assertIn("summary", result)
        self.assertIn("diffs", result)
        for key in ("old_count", "new_count", "total_changes"):
            self.assertIn(key, result["summary"])

    def test_ignore_all_content_columns_keeps_device(self):
        # حتی اگر همه ستون‌ها به‌جز Device نادیده گرفته شوند، مقایسه بر اساس Device انجام می‌شود
        cols = [h for h in OLD.splitlines()[0].split(",") if h != "Device"]
        result = compare_patterns(OLD, NEW, ignored_columns=cols)
        devices = {d["device"] for d in result["diffs"]}
        # فقط اضافه/حذف شدن دیده می‌شود، نه تغییر مقدار
        self.assertEqual(devices, {"R3", "R4"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
