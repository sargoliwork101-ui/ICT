# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های «⚙ تنظیمات» (اندازهٔ فونت / متن چاپ آزمایشی) — خالص
# Version: 1.28.5
# -------------------------------------------------------------------
import os
import sys
import unittest
import inspect

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import printing  # noqa: E402
import app_core  # noqa: E402


class TestSettingsTextHygiene(unittest.TestCase):
    """متن‌های تب تنظیمات باید کوتاه، خوانا و بدون جای‌نگهدار «؟» باشند.

    گزارش صاحب پروژه با تصویر: «اینو مرتب کن، نوشته‌های اضافی رو پاک کن».
    سه ایراد دیده‌شده:
      - «۱۰ mmmm»: چسبیدن mm به عدد و شکستن کلمه در wraplength
      - «فرم ؟ | عرض ؟ | ارتفاع ؟»: جای‌نگهدار خالی وقتی DEVMODE خوانده نمی‌شد
      - جمله‌های بلند چندخطی زیر هر فیلد
    """

    def _src(self):
        return open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()

    def test_no_placeholder_question_marks_in_driver_status(self):
        src = self._src()
        self.assertNotIn("فرم پیش‌فرض', '?'", src,
                         "جای‌نگهدار «؟» برای فرم درایور حذف نشده")
        self.assertNotIn("عرض کاغذ', '?'", src)
        self.assertNotIn("ارتفاع کاغذ', '?'", src)

    def test_no_glued_mm_suffix(self):
        """«{...:g}mm» عدد و واحد را می‌چسباند و Tk وسط کلمه می‌شکند."""
        src = self._src()
        self.assertNotIn("lw + 20:g}×{lh + 20:g}mm", src,
                         "mm به عدد چسبیده — «۱۰ mmmm» می‌سازد")

    def test_settings_headers_are_short(self):
        src = self._src()
        for expected in ('text="ابعاد لیبل (میلی‌متر):"',
                         'text="صفحهٔ سفید پیش‌نمایش (میلی‌متر):"',
                         'text="اندازهٔ فونت چاپ (پیکسل، ۶ تا ۱۲۰):"',
                         'text="تم رنگی برنامه:"'):
            self.assertIn(expected, src, f"عنوان کوتاه نشده: {expected}")

    def test_no_long_explanatory_sentences_in_settings(self):
        """هیچ Label تب تنظیمات نباید جملهٔ بلند توضیحی داشته باشد."""
        import re
        src = self._src()
        start = src.index("nb.add(tab_theme")
        end = src.index("def _mm(text)", start)
        chunk = src[start:end]
        texts = re.findall(r'text=f?"([^"]{55,})"', chunk)
        offenders = [t for t in texts
                     if "{" not in t
                     and "چاپ و ابعاد" not in t
                     and "متن چاپ آزمایشی" not in t
                     and "تشخیص تکرار PASS" not in t
                     and "پشتیبان و بازگردانی" not in t
                     and "ظاهر برنامه" not in t]
        self.assertEqual(offenders, [],
                         "متن توضیحی بلند در تنظیمات ماند: " + str(offenders))

    def test_theme_tab_has_no_long_footer(self):
        src = self._src()
        self.assertNotIn("مشکی خالص» تیره‌ترین حالت است", src,
                         "توضیح دو خطی تم حذف نشده")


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

class TestResolveFontPx(unittest.TestCase):
    def test_panel_wins_when_valid(self):
        self.assertEqual(printing.resolve_font_px("22", "34"), 22)
        self.assertEqual(printing.resolve_font_px(" 18 ", "34"), 18)

    def test_empty_panel_falls_back_to_global(self):
        self.assertEqual(printing.resolve_font_px("", "48"), 48)
        self.assertEqual(printing.resolve_font_px(None, "48"), 48)
        self.assertEqual(printing.resolve_font_px("   ", "48"), 48)

    def test_invalid_panel_falls_back(self):
        self.assertEqual(printing.resolve_font_px("abc", "40"), 40)

    def test_everything_invalid_gives_default(self):
        import printing as P
        self.assertEqual(printing.resolve_font_px("abc", "xyz"), P.FONT_HEIGHT_PX)
