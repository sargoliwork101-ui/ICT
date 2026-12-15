# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

from printing import layout_lines


class TestLayout(unittest.TestCase):
    def test_box_created_for_pass(self):
        lay = layout_lines("QC PASSED\nDate: x", True, 800, 600)
        self.assertIsNotNone(lay["box"])
        self.assertEqual(len(lay["lines"]), 2)
        self.assertLess(lay["box"][1], lay["lines"][0][1], "کادر باید بالای متن شروع شود")

    def test_no_box_for_fail(self):
        lay = layout_lines("QC FAILED", False, 800, 600)
        self.assertIsNone(lay["box"])
        self.assertEqual(len(lay["lines"]), 1)

    def test_margins_respected(self):
        lay = layout_lines("a\nb\nc", True, 800, 600, margin=40)
        self.assertTrue(all(x >= 40 for x, _, _ in lay["lines"]))


    def test_tiny_page_content_stays_inside(self):
        """صفحهٔ 238x107 (همان چیزی که درایور آن کاربر گزارش کرد).

        مورد۲: پیش‌فرض آزاد است و محتوای بلندتر از صفحه را جابه‌جا نمی‌کند؛
        داخل‌ماندن فقط با ابزار تشخیص clamp=True برقرار است.
        """
        safe = layout_lines("ICT Printer\nچاپ آزمایشی موفق بود", True, 238, 107,
                            clamp=True)
        for x, y, _ in safe["lines"]:
            self.assertGreaterEqual(y, 0)
            self.assertLess(y, 107)
        self.assertIsNotNone(safe["box"])
        x1, y1, x2, y2 = safe["box"]
        self.assertLessEqual(y2, 107)
        self.assertLessEqual(x2, 238)
        # پیش‌فرض آزاد: خط اول در جای طبیعی‌اش می‌نشیند (بدون جابه‌جایی خودکار)
        free = layout_lines("ICT Printer\nچاپ آزمایشی موفق بود", True, 238, 107)
        self.assertGreater(free["lines"][0][1], safe["lines"][0][1],
                          "پیش‌فرض نباید محتوا را بالا بکشد (مورد۲)")

    def test_tiny_page_no_box_stays_inside(self):
        lay = layout_lines("QC FAILED\nDate: x", False, 238, 107)
        for x, y, _ in lay["lines"]:
            self.assertLess(y, 107)


if __name__ == "__main__":
    unittest.main()
