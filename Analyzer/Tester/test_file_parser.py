# -*- coding: utf-8 -*-
"""
تست پارسر فایل گزارش ICT — file_parser.py
اجرا: python -m unittest Tester.test_file_parser -v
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

    def test_ohms_suffix(self):
        self.assertEqual(convert_to_numeric("10ohms"), 10.0)
        self.assertEqual(convert_to_numeric("4.7k ohm"), 4700.0)

    def test_case_insensitive(self):
        self.assertAlmostEqual(convert_to_numeric("10k"), 10000.0)
        self.assertAlmostEqual(convert_to_numeric("10K"), 10000.0)
        self.assertAlmostEqual(convert_to_numeric("2G"), 2e9)

    def test_milli_vs_mega(self):
        self.assertAlmostEqual(convert_to_numeric("4.7M"), 4.7e-3)   # m تنها = میلی
        self.assertAlmostEqual(convert_to_numeric("4.7meg"), 4.7e6)  # meg = مگا

    def test_negative_value(self):
        self.assertAlmostEqual(convert_to_numeric("-3k"), -3000.0)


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

    def _content_with_date(self, date_str):
        return (
            f"Date: {date_str}\nTime: 10:00:00\nStatus: PASS\n"
            "Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result\n"
            "1 B1 R R1 10K 123 124 A1 20 20 20 10K 0.1 PASS\n"
        )

    def _date_of(self, date_str):
        data = parse_ict_file(self._write(self._content_with_date(date_str)))
        return data["date"]

    def test_iso_date_format(self):
        self.assertEqual(self._date_of("2025-12-01"), "2025-12-01")

    def test_us_date_format_default(self):
        # US با سال چهار رقمی: پیش‌فرض ماه/روز (تصمیم برای B3)
        self.assertEqual(self._date_of("12/01/2025"), "2025-12-01")

    def test_us_date_format_unambiguous(self):
        # عدد دوم بزرگ‌تر از ۱۲ → قطعاً ماه US است
        self.assertEqual(self._date_of("01/25/2025"), "2025-01-25")

    def test_day_first_date_format_unambiguous(self):
        # عدد اول بزرگ‌تر از ۱۲ → قطعاً روز است
        self.assertEqual(self._date_of("25/12/2025"), "2025-12-25")

    def test_slash_variants_year_order(self):
        self.assertEqual(self._date_of("2025/12/01"), "2025-12-01")
        self.assertEqual(self._date_of("2025.12.01"), "2025-12-01")

    def test_dot_and_dash_numeric(self):
        self.assertEqual(self._date_of("25.01.2025"), "2025-01-25")   # day-first
        self.assertEqual(self._date_of("25-01-2025"), "2025-01-25")   # day-first
        self.assertEqual(self._date_of("01-25-2025"), "2025-01-25")   # US unambiguous
        self.assertEqual(self._date_of("12.01.2025"), "2025-12-01")   # US default

    def test_two_digit_year(self):
        self.assertEqual(self._date_of("12/01/25"), "2025-12-01")

    def test_month_name_formats(self):
        self.assertEqual(self._date_of("01 Dec 2025"), "2025-12-01")
        self.assertEqual(self._date_of("1 December 2025"), "2025-12-01")
        self.assertEqual(self._date_of("Dec 01, 2025"), "2025-12-01")
        self.assertEqual(self._date_of("01-Dec-2025"), "2025-12-01")

    def test_unparseable_date_stored_raw(self):
        # تاریخ ناشناس → متن خام ذخیره می‌شود (رفتار fallback)
        self.assertEqual(self._date_of("NotADate"), "NotADate")

    def test_latin1_file(self):
        fd, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "wb") as f:
            f.write("Date: 2025-12-01\nTime: 10:00:00\nStatus: PASS\n".encode("latin-1"))
            f.write("Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result\n".encode("latin-1"))
            f.write("1 B1 R R\xd61 10K 123 124 A1 20 20 20 10K 0.1 PASS\n".encode("latin-1"))
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        data = parse_ict_file(path)
        self.assertIsNotNone(data)
        self.assertEqual(len(data["rows"]), 1)

    def test_rows_only_with_14_columns(self):
        # ردیف با ۱۳ ستون (بدون T+ دوم) نادیده گرفته می‌شود — رفتار فعلی کد
        content = (
            "Date: 2025-12-01\nTime: 10:00:00\nStatus: PASS\n"
            "Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result\n"
            "1 B1 R R1 10K 123 124 A1 20 20 10K 0.2 PASS\n"      # 13 ستون
            "2 B1 R R2 10K 123 124 A1 20 20 20 10K 0.2 PASS\n"    # 14 ستون
        )
        data = parse_ict_file(self._write(content))
        self.assertEqual(len(data["rows"]), 1)
        self.assertEqual(data["rows"][0]["Device"], "R2")

    def test_empty_file_returns_none(self):
        self.assertIsNone(parse_ict_file(self._write("")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
