# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401  (sys.path helpers Code/)

import parser as ict_parser


class TestParseReport(unittest.TestCase):
    def test_pass_sample(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("pass_sample.txt"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["status"], "PASS")
        self.assertEqual(parsed["date"], "01/05/26")
        self.assertEqual(parsed["time"], "07:28:43")
        self.assertEqual(parsed["serial"], "")          # Serial خالی در نمونه واقعی
        self.assertEqual(parsed["unique_id"], "01/05/26 07:28:43")

    def test_fail_sample(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("fail_sample.txt"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["status"], "FAIL")

    def test_serial_takes_priority(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("serial_sample.txt"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["serial"], "SN-2601-0042")
        self.assertEqual(parsed["unique_id"], "SN-2601-0042")

    def test_broken_file_is_error(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("broken_sample.txt"))
        self.assertFalse(parsed["ok"])
        self.assertTrue(parsed["error"])

    def test_bom_is_tolerated(self):
        with open(helpers.sample_path("pass_sample.txt"), "rb") as fh:
            text = fh.read()
        parsed = ict_parser.parse_ict_text((b"\xef\xbb\xbf" + text).decode("utf-8-sig"))
        self.assertTrue(parsed["ok"])

    def test_missing_status_is_error(self):
        parsed = ict_parser.parse_ict_text("Date: 01/05/26\nTime: 07:00:00\n")
        self.assertFalse(parsed["ok"])

    def test_unique_id_parts(self):
        parsed = {"serial": "SN-1", "date": "01/05/26", "time": "07:28:43"}
        # پیش‌فرض (None) = رفتار قدیمی
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt"), "SN-1")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", ["serial"]), "SN-1")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", ["serial", "date", "time"]),
                         "SN-1 | 01/05/26 | 07:28:43")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", ["date", "time"]),
                         "01/05/26 | 07:28:43")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", ["filename"]), "f.txt")
        # [] یعنی ضدتکرار خاموش — شناسهٔ نمایشی همچنان محاسبه می‌شود
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", []), "SN-1")
        # بخش‌های تیک‌خورده خالی باشند ← fallback
        empty = {"serial": "", "date": "", "time": ""}
        self.assertEqual(ict_parser.build_unique_id(empty, "f.txt", ["serial"]), "f.txt")

    def test_unique_id_fallback_to_filename(self):
        uid = ict_parser.build_unique_id({"serial": "", "date": "", "time": ""}, "Board 1_x.txt")
        self.assertEqual(uid, "Board 1_x.txt")


if __name__ == "__main__":
    unittest.main()



class TestFailRows(unittest.TestCase):
    """هر خطای گزارش FAIL = یک ردیف جدا برای لاگ خطاها (۱.۶۶.۵۷)."""

    def test_fail_sample_rows_are_parsed(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("fail_sample.txt"))
        rows = parsed.get("rows") or []
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["step"], "1")
        self.assertEqual(rows[0]["device"], "RA1")
        self.assertEqual(rows[2]["error_pct"], "-50%")
        self.assertEqual(rows[2]["result"], "FAIL")

    def test_pass_sample_rows_are_parsed_too(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("pass_sample.txt"))
        self.assertEqual(len(parsed.get("rows") or []), 3)

    def test_broken_file_has_no_rows(self):
        parsed = ict_parser.parse_report_file(helpers.sample_path("broken_sample.txt"))
        self.assertEqual(parsed.get("rows") or [], [])

    def test_real_upload_format_without_result_column(self):
        # فایل واقعی دستگاه: بدون ستون Result و با CRLF
        text = ("Product Name: \r\n"
                "Serial Number: SN9\r\n"
                "Status: FAIL\r\n"
                "Date: 12/15/26\r\n"
                "Time: 15:22:27\r\n"
                "Step\tBoard\tType\tDevice\tIdeal\tCH+\tCH-\tLC\tSTD\tT+\tT-\tMeas\tError%\r\n"
                "745\t1\tJ\tREL1_1_2\t200\t101\t107\tB1\t200\t0\t0\t0.823\t-99%\r\n"
                "749\t1\tJ\tREL1_5_6\t200\t100\t101\tB1\t200\t0\t0\t0.854\t-99%\r\n\r\n")
        parsed = ict_parser.parse_ict_text(text)
        self.assertTrue(parsed["ok"])
        rows = parsed.get("rows") or []
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["step"], "745")
        self.assertEqual(rows[0]["ch_p"], "101")
        self.assertEqual(rows[0]["error_pct"], "-99%")
        self.assertEqual(rows[0].get("result"), "")
