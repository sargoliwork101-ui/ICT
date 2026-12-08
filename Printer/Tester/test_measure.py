# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های سنجش پر شدگی/خودکار فونت (measure_layout / auto_fit_font)
# Version: 1.17.0
# -------------------------------------------------------------------
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402

PAGE_W, PAGE_H = 320, 240          # 40×30mm @203dpi
PAGE_W_BIG, PAGE_H_BIG = 800, 600


class TestEstimateTextWidth(unittest.TestCase):
    def test_scales_with_font(self):
        w10 = printing.estimate_text_width("123456", 10)
        w20 = printing.estimate_text_width("123456", 20)
        self.assertGreater(w20, w10)
        self.assertAlmostEqual(w20, w10 * 2, delta=2)

    def test_wider_string_is_wider(self):
        self.assertGreater(printing.estimate_text_width("123456789", 20),
                           printing.estimate_text_width("123", 20))

    def test_farsi_chars_count(self):
        self.assertGreater(printing.estimate_text_width("سریال تست", 20), 0)

    def test_invalid_font_returns_zero(self):
        self.assertEqual(printing.estimate_text_width("abc", 0), 0.0)
        self.assertEqual(printing.estimate_text_width("abc", "x"), 0.0)


class TestMeasureLayout(unittest.TestCase):
    def test_measures_lines_with_widths(self):
        m = printing.measure_layout("abc\nde", False, PAGE_W_BIG, PAGE_H_BIG, font_height=20)
        self.assertEqual(len(m["lines"]), 2)
        self.assertTrue(all(len(t) == 4 for t in m["lines"]))  # (x, y, text, width)
        self.assertGreater(m["max_line_width"], 0)
        self.assertGreater(m["text_block_height"], 0)

    def test_fits_status_ok_on_big_page(self):
        m = printing.measure_layout("HI", False, PAGE_W_BIG, PAGE_H_BIG, font_height=14)
        self.assertEqual(m["status"], "ok")
        self.assertTrue(m["fits"])
        self.assertFalse(m["off_right"])

    def test_overflow_on_tiny_page_and_huge_font(self):
        m = printing.measure_layout("این یک متن نسبتاً طولانی برای تست است", True,
                                    PAGE_W, PAGE_H, font_height=34)
        self.assertEqual(m["status"], "overflow")
        self.assertFalse(m["fits"])

    def test_offset_pushes_content_off_page(self):
        m = printing.measure_layout("abc", False, PAGE_W_BIG, PAGE_H_BIG,
                                    font_height=20, offset_x_px=2000)
        self.assertTrue(m["off_right"])
        self.assertEqual(m["status"], "overflow")

    def test_negative_offset_pushes_off_left(self):
        m = printing.measure_layout("abc", False, PAGE_W_BIG, PAGE_H_BIG,
                                    font_height=20, offset_x_px=-50)
        self.assertTrue(m["off_left"])

    def test_height_ratio_uses_box_when_boxed(self):
        boxed = printing.measure_layout("a", True, PAGE_W_BIG, PAGE_H_BIG, font_height=20)
        plain = printing.measure_layout("a", False, PAGE_W_BIG, PAGE_H_BIG, font_height=20)
        self.assertGreater(boxed["height_ratio"], plain["height_ratio"])

    def test_width_ratio_fraction_of_content_width(self):
        m = printing.measure_layout("aaaaaaaa", False, PAGE_W_BIG, PAGE_H_BIG, font_height=20)
        expected = m["max_line_width"] / m["content_width"]
        self.assertAlmostEqual(m["width_ratio"], expected, places=3)

    def test_measure_fn_injection_overrides_estimate(self):
        m = printing.measure_layout("hello", False, PAGE_W_BIG, PAGE_H_BIG,
                                    font_height=20, measure_fn=lambda t: 1234)
        self.assertEqual(m["max_line_width"], 1234)
        self.assertTrue(all(w == 1234 for *_x, w in m["lines"]))


class TestAutoFitFont(unittest.TestCase):
    def test_returns_font_within_bounds(self):
        f = printing.auto_fit_font("HI", True, PAGE_W_BIG, PAGE_H_BIG)
        self.assertTrue(6 <= f <= 120)

    def test_fitted_font_actually_fits(self):
        text = "سریال: 123456\nتاریخ: 07/12/26\nنتیجه: PASS"
        f = printing.auto_fit_font(text, True, PAGE_W, PAGE_H)
        m = printing.measure_layout(text, True, PAGE_W, PAGE_H, font_height=f)
        self.assertTrue(m["fits"])

    def test_impossible_page_returns_font_min(self):
        f = printing.auto_fit_font("متن خیلی خیلی خیلی طولانی که هرگز جا نمی‌شود حتی با کوچک‌ترین فونت",
                                   True, 20, 20, font_min=6, font_max=120)
        self.assertEqual(f, 6)

    def test_monotonic_larger_text_gets_smaller_or_equal_font(self):
        small = printing.auto_fit_font("HI", True, PAGE_W, PAGE_H)
        big = printing.auto_fit_font("HI HI HI HI HI HI HI HI HI HI", True, PAGE_W, PAGE_H)
        self.assertGreaterEqual(small, big)


if __name__ == "__main__":
    unittest.main()
