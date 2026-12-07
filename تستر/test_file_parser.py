# -*- coding: utf-8 -*-
"""
تست پارسر فایل گزارش ICT — file_parser.py
اجرا: python -m unittest تستر.test_file_parser -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

from file_parser import convert_to_numeric, parse_ict_file


class TestConvertToNumeric(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(convert_to_numeric("10"), 10.0)
        self.assertEqual(convert_to_numeric("4.7"), 4.7)

    def test_kilo(self):
        self.assertAlmostEqual(convert_to_numeric("10K"), 10000.0)
        self.assertAlmostEqual(convert_to_numeric("4.7K"), 4700.0)

    def test_micro_nano(self):
        self.assertAlmostEqual(convert_to_numeric("100n"), 100e-9)
        self.assertAlmostEqual(convert_to_numeric("4.7u"), 4.7e-6)

    def test_mega(self):
        self.assertAlmostEqual(convert_to_numeric("1meg"), 1e6)

    def test_percent(self):
        # رفتار فعلی کد: '%' در regex واحد نیست، پس 50% همان 50.0 برمی‌گردد
        self.assertAlmostEqual(convert_to_numeric("50%"), 50.0)

    def test_empty_and_invalid(self):
        self.assertEqual(convert_to_numeric(""), 0.0)
        self.assertEqual(convert_to_numeric(None), 0.0)
        self.assertEqual(convert_to_numeric("abc"), 0.0)


class TestParseIctFile(unittest.TestCase):
    def _write(self, content):
        fd, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return path

    def test_parse_pass_report(self):
        content = (
            "Date: 2025-12-01\n"
            "Time: 14:30:00\n"
            "Status: PASS\n"
            "Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result\n"
            "1 B1 R R1 10K 123 124 A1 20 20 20 10.02K 0.2 PASS\n"
            "2 B1 R R2 4.7K 123 124 A1 20 20 20 4.68K 0.4 PASS\n"
        )
        data = parse_ict_file(self._write(content))
        self.assertIsNotNone(data)
        self.assertEqual(data["status"], "PASS")
        self.assertEqual(data["date"], "2025-12-01")
        self.assertEqual(data["time"], "14:30:00")
        self.assertEqual(len(data["rows"]), 2)
        self.assertEqual(data["rows"][0]["Device"], "R1")
        self.assertEqual(data["rows"][0]["Board"], "B1")
        self.assertEqual(data["rows"][0]["LC"], "A1")
        self.assertAlmostEqual(data["rows"][0]["Ideal_Val"], 10000.0)

    def test_parse_fail_report(self):
        content = (
            "Date: 2025-12-02\n"
            "Time: 09:00:00\n"
            "Status: FAIL\n"
            "Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result\n"
            "1 B1 C C1 100n 1 2 A1 20 20 20 50n 50.0 FAIL\n"
        )
        data = parse_ict_file(self._write(content))
        self.assertEqual(data["status"], "FAIL")
        self.assertEqual(data["rows"][0]["Result"], "FAIL")

    def test_missing_file_raises(self):
        # رفتار فعلی کد: FileNotFoundError پرتاب می‌شود (فقط UnicodeDecodeError گرفته می‌شود)
        with self.assertRaises(FileNotFoundError):
            parse_ict_file("/nonexistent/path.txt")

    def test_empty_file_returns_none(self):
        self.assertIsNone(parse_ict_file(self._write("")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
