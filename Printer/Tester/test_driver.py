# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های خلاصهٔ DEVMODE و فرم‌ها — بدون ویندوز (ورودی ساختگی)
# Version: 1.28.0
# -------------------------------------------------------------------
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402


class TestSummarizeDevmode(unittest.TestCase):
    def test_none_and_garbage_are_empty(self):
        self.assertEqual(printing.summarize_devmode(None), [])
        self.assertEqual(printing.summarize_devmode("junk"), [])

    def test_extracts_known_fields_persian_labels(self):
        dm = {"FormName": "Custom Label 40x30", "PaperSize": 256, "Orientation": 1,
              "Copies": 1, "DriverData": b"\x00" * 5000, "UnknownKey": "skip me"}
        rows = dict(printing.summarize_devmode(dm))
        self.assertEqual(rows["فرم پیش‌فرض"], "Custom Label 40x30")
        self.assertEqual(rows["کد اندازهٔ کاغذ (PaperSize)"], "256")
        self.assertEqual(rows["جهت (1=عمودی، 2=افقی)"], "1")
        self.assertNotIn("DriverData", str(rows))
        self.assertNotIn("UnknownKey", str(rows))

    def test_tenth_mm_conversion_and_zero_skipped(self):
        dm = {"PaperWidth": 400, "PaperHeight": 300}
        rows = dict(printing.summarize_devmode(dm))
        self.assertIn("40.0 میلی‌متر", rows["عرض کاغذ"])
        self.assertIn("30.0 میلی‌متر", rows["ارتفاع کاغذ"])
        dm_zero = {"PaperWidth": 0, "PaperHeight": 0}
        self.assertEqual(printing.summarize_devmode(dm_zero), [])


class TestFormatForms(unittest.TestCase):
    def test_formats_millimeters(self):
        forms = [{"pName": "40x30mm Label", "Size": (40000, 30000)},
                 {"pName": "A4", "Size": (210000, 297000)}]
        rows = printing.format_forms(forms)
        self.assertEqual(rows[0], "40x30mm Label — 40×30 میلی‌متر")
        self.assertEqual(rows[1], "A4 — 210×297 میلی‌متر")

    def test_missing_size_still_lists_name(self):
        self.assertEqual(printing.format_forms([{"pName": "NoSize"}]), ["NoSize"])
        self.assertEqual(printing.format_forms([]), [])
        self.assertEqual(printing.format_forms(None), [])


if __name__ == "__main__":
    unittest.main()
