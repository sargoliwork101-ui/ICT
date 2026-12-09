# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های جایگاه لیبل (آفست روی ریبون) — ریاضی خالص، بدون GDI
# Version: 1.28.5
# -------------------------------------------------------------------
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402


class TestMMToPXAndParse(unittest.TestCase):
    def test_parse_empty_is_zero(self):
        self.assertEqual(printing.parse_offset(""), 0.0)
        self.assertEqual(printing.parse_offset("   "), 0.0)

    def test_parse_positive_negative(self):
        self.assertEqual(printing.parse_offset("2"), 2.0)
        self.assertEqual(printing.parse_offset("-1.5"), -1.5)
        self.assertEqual(printing.parse_offset("3,25"), 3.25)  # کاما به نقطه

    def test_parse_invalid_raises_persian_message(self):
        with self.assertRaises(ValueError):
            printing.parse_offset("abc")

    def test_parse_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            printing.parse_offset("150")


class TestLayoutOffsets(unittest.TestCase):
    def test_lines_shifted_by_offset(self):
        plain = printing.layout_lines("a\nb", False, 800, 600)
        moved = printing.layout_lines("a\nb", False, 800, 600, offset_x_px=20, offset_y_px=30)
        for (x1, y1, t1), (x2, y2, t2) in zip(plain["lines"], moved["lines"]):
            self.assertEqual((x2 - x1, y2 - y1, t1), (20, 30, t1))
            self.assertEqual(t2, t1)

    def test_box_is_fixed_while_text_moves(self):
        """v1.31.4: کادر مرز لیبل است و **ثابت** می‌ماند؛ فقط متن جابه‌جا می‌شود.

        قبلاً کادر هم با آفست حرکت می‌کرد و کاربر مرجعی برای تنظیم نوشته نداشت
        («کادر سفید زیر نوشته چرا جابه‌جا می‌شه»).
        """
        plain = printing.layout_lines("x", True, 800, 600)
        moved = printing.layout_lines("x", True, 800, 600, offset_x_px=10, offset_y_px=15)
        self.assertEqual(plain["box"], moved["box"], "کادر نباید با آفست حرکت کند")
        self.assertEqual((moved["lines"][0][0] - plain["lines"][0][0],
                          moved["lines"][0][1] - plain["lines"][0][1]), (10, 15),
                         "متن باید با آفست جابه‌جا شود")

    def test_zero_offset_matches_default(self):
        a = printing.layout_lines("a\nb", True, 800, 600)
        b = printing.layout_lines("a\nb", True, 800, 600, offset_x_px=0, offset_y_px=0)
        self.assertEqual(a, b)

    def test_print_label_accepts_mm_kwargs(self):
        import inspect
        params = inspect.signature(printing.print_label).parameters
        self.assertIn("offset_x_mm", params)
        self.assertIn("offset_y_mm", params)

    def test_process_report_accepts_mm_kwargs(self):
        import inspect
        import app_core
        params = inspect.signature(app_core.process_report).parameters
        self.assertIn("offset_x_mm", params)
        self.assertIn("offset_y_mm", params)


if __name__ == "__main__":
    unittest.main()
