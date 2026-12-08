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
        text = open(helpers.sample_path("pass_sample.txt"), "rb").read()
        parsed = ict_parser.parse_ict_text((b"\xef\xbb\xbf" + text).decode("utf-8-sig"))
        self.assertTrue(parsed["ok"])

    def test_missing_status_is_error(self):
        parsed = ict_parser.parse_ict_text("Date: 01/05/26\nTime: 07:00:00\n")
        self.assertFalse(parsed["ok"])

    def test_unique_id_modes(self):
        parsed = {"serial": "SN-1", "date": "01/05/26", "time": "07:28:43"}
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", "auto"), "SN-1")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", "serial_datetime"),
                         "SN-1 | 01/05/26 07:28:43")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", "datetime"),
                         "01/05/26 07:28:43")
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", "filename"), "f.txt")
        # none: uid برای تاریخچه محاسبه می‌شود ولی ضدتکرار اعمال نمی‌شود (تست در app_core)
        self.assertEqual(ict_parser.build_unique_id(parsed, "f.txt", "none"), "SN-1")
        # datetime بدون تاریخ/ساعت → به auto برمی‌گردد
        empty = {"serial": "SN-2", "date": "", "time": ""}
        self.assertEqual(ict_parser.build_unique_id(empty, "f.txt", "datetime"), "SN-2")

    def test_unique_id_fallback_to_filename(self):
        uid = ict_parser.build_unique_id({"serial": "", "date": "", "time": ""}, "Board 1_x.txt")
        self.assertEqual(uid, "Board 1_x.txt")


if __name__ == "__main__":
    unittest.main()
