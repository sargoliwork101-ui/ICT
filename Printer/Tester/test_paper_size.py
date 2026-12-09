# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های اندازهٔ سفارشی کاغذ/DEVMODE — خالص، بدون ویندوز
# Version: 1.28.3
# -------------------------------------------------------------------
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402


class TestBuildUserDevmode(unittest.TestCase):
    def test_sets_custom_size_fields(self):
        dm = printing.build_user_devmode({"FormName": "Old", "Fields": 0}, 40, 30)
        self.assertEqual(dm["PaperSize"], printing.DMPAPER_USER)
        self.assertEqual(dm["PaperWidth"], 400)
        self.assertEqual(dm["PaperHeight"], 300)
        for bit in (printing.DM_PAPERSIZE, printing.DM_PAPERLENGTH, printing.DM_PAPERWIDTH):
            self.assertTrue(dm["Fields"] & bit)
        self.assertEqual(dm["FormName"], "Old")  # سایر فیلدها حفظ می‌شوند

    def test_input_dict_not_mutated(self):
        src = {"PaperWidth": 999, "Fields": 0}
        printing.build_user_devmode(src, 50, 25)
        self.assertEqual(src["PaperWidth"], 999)

    def test_existing_fields_bits_preserved(self):
        dm = printing.build_user_devmode({"Fields": 0x40}, 40, 30)
        self.assertTrue(dm["Fields"] & 0x40)

    def test_out_of_range_rejected(self):
        for bad in (0, 4, 301, "abc", None):
            with self.assertRaises((ValueError, TypeError)):
                printing.build_user_devmode({}, bad, 30)
            with self.assertRaises((ValueError, TypeError)):
                printing.build_user_devmode({}, 40, bad)

    def test_set_custom_paper_size_signature(self):
        import inspect
        params = inspect.signature(printing.set_custom_paper_size).parameters
        self.assertIn("printer_name", params)
        self.assertIn("width_mm", params)
        self.assertIn("height_mm", params)


if __name__ == "__main__":
    unittest.main()


class TestFormatPhysicalCaps(unittest.TestCase):
    def test_none_caps(self):
        out = printing.format_physical_caps(None)
        self.assertIn("در دسترس نیست", out)

    def test_formats_values(self):
        caps = {"printable_px": (320, 240), "printable_mm": (40, 30),
                "physical_px": (320, 240), "physical_offset_px": (0, 0),
                "dpi": (203, 203)}
        out = printing.format_physical_caps(caps)
        self.assertIn("320×240px", out)
        self.assertIn("40×30mm", out)
        self.assertIn("203dpi", out)

    def test_format_handles_missing_keys(self):
        self.assertIsInstance(printing.format_physical_caps({}), str)
