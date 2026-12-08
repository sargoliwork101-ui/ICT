# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های «⚙ تنظیمات» (اندازهٔ فونت / متن چاپ آزمایشی) — خالص
# Version: 1.12.0
# -------------------------------------------------------------------
import os
import sys
import unittest
import inspect

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402
import app_core  # noqa: E402


class TestParseFontPx(unittest.TestCase):
    def test_valid_range(self):
        self.assertEqual(printing.parse_font_px("34"), 34)
        self.assertEqual(printing.parse_font_px("6"), 6)
        self.assertEqual(printing.parse_font_px("120"), 120)
        self.assertEqual(printing.parse_font_px(" 48 "), 48)

    def test_invalid_and_range(self):
        for bad in ("abc", "", "5", "121", "0", "-3", None):
            with self.assertRaises((ValueError, TypeError)):
                printing.parse_font_px(bad)

    def test_signatures_carry_font(self):
        outer = inspect.signature(printing.print_label).parameters
        inner = inspect.signature(printing._print_label_impl).parameters
        core = inspect.signature(app_core.process_report).parameters
        for params in (outer, inner, core):
            self.assertIn("font_height_px", params)

    def test_print_label_accepts_font_kwarg(self):
        with self.assertRaises(RuntimeError):
            printing.print_label("", "x", font_height_px=22)


if __name__ == "__main__":
    unittest.main()
