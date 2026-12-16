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
        with open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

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
        # v1.31.14: عنوان‌های جدول حالا پارامتر _dim_row هستند (کوتاه و هم‌تراز)
        for expected in ('_dim_row(0, "ابعاد لیبل:"',
                         '_dim_row(1, "صفحهٔ سفید:"',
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


class TestSettingsFieldAlignment(unittest.TestCase):
    """کادرهای عدد باید با grid هم‌تراز باشند، نه هر ردیف مستقلاً.

    درخواست: «کادرهای اعداد رو الاین کن که قشنگ دیده بشه».
    باگی که خودم ساختم: ترتیب ستون‌های grid در RTL برعکس است. در grid
    ستون ۰ چپ‌ترین است، ولی در یک رابط راست‌به‌چپ عنوان باید راست‌ترین
    باشد. ترتیب غلط، جدول را از لبهٔ راست تب جدا می‌کند.
    """

    def _src(self):
        with open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def _dims_block(self):
        src = self._src()
        start = src.index("dims = tk.Frame(tab_print")
        return src[start:src.index("# راهنمای کوتاه زیر جدول", start)]

    def test_uses_grid_not_separate_frames(self):
        """چیدمان باید grid مشترک باشد؛ Frame جدا برای هر ردیف = ناهم‌ترازی."""
        src = self._src()
        start = src.index("# --- ابعاد لیبل و صفحهٔ سفید")
        chunk = src[start:src.index("# --- تشخیص تکرار PASS", start)]
        self.assertIn(".grid(", chunk, "از grid استفاده نمی‌شود")
        self.assertNotIn("paper_row", chunk,
                         "ردیف جداگانهٔ قدیمی (paper_row) هنوز هست")
        self.assertNotIn("canvas_row", chunk,
                         "ردیف جداگانهٔ قدیمی (canvas_row) هنوز هست")

    def test_rtl_column_order_title_first(self):
        """در RTL عنوان باید ستون ۰ (راست‌ترین) باشد."""
        block = self._dims_block()
        # بلوکِ ساخت عنوان تا انتهای همان فراخوانی grid
        idx = block.index("text=title")
        chunk = block[idx:idx + 400]
        self.assertIn("column=0", chunk,
                      "عنوان در ستون ۰ نیست — در RTL باید راست‌ترین ستون باشد")

    def test_both_entries_share_columns(self):
        """هر دو کادر عدد باید در ستون‌های ۲ و ۴ باشند (ثابت، نه متغیر)."""
        block = self._dims_block()
        self.assertIn("column=2", block, "کادر ارتفاع ستون ثابت ندارد")
        self.assertIn("column=4", block, "کادر عرض ستون ثابت ندارد")

    def test_entry_columns_have_min_width(self):
        """ستون‌های کادر باید حداقل عرض داشته باشند تا کادرها یک‌اندازه شوند."""
        block = self._dims_block()
        self.assertIn("minsize=ENTRY_MIN", block,
                      "ستون‌های کادر حداقل عرض ندارند — کادرها یک‌اندازه نمی‌شوند")

    def test_all_entries_same_width(self):
        """همهٔ کادرهای عدد از یک عرض ثابت استفاده کنند."""
        block = self._dims_block()
        self.assertIn("width=ENTRY_W", block,
                      "کادرها عرض ثابت مشترک ندارند")
        self.assertEqual(block.count("width=ENTRY_W"), 2,
                         "هر دو کادر باید width=ENTRY_W داشته باشند")

    def test_hint_spans_all_columns(self):
        """راهنما باید زیر کل جدول باشد، نه فقط ستون اول."""
        src = self._src()
        idx = src.index("canvas_hint.grid(")
        self.assertIn("columnspan=5", src[idx:idx + 200],
                      "راهنما کل عرض جدول را نمی‌گیرد")


class TestPhysicalCapsLineRemoved(unittest.TestCase):
    """درخواست: «اون یک خط آفست فیزیکی ... پاک کن»."""

    def _src(self):
        with open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_driver_hint_removed(self):
        src = self._src()
        self.assertNotIn("driver_hint", src,
                         "ویجت خط آفست فیزیکی حذف نشده")

    def test_physical_caps_not_shown_in_settings(self):
        src = self._src()
        start = src.index("# --- ابعاد لیبل و صفحهٔ سفید")
        chunk = src[start:src.index("# --- تشخیص تکرار PASS", start)]
        self.assertNotIn("format_physical_caps", chunk,
                         "خط آفست فیزیکی هنوز در تنظیمات نمایش داده می‌شود")
        self.assertNotIn("phys_txt", chunk)

    def test_helper_still_exists_in_printing(self):
        """تابع خالص باید بماند — فقط نمایشش حذف شده، نه خودش."""
        self.assertTrue(hasattr(printing, "format_physical_caps"),
                        "تابع format_physical_caps بی‌دلیل پاک شده")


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

    def test_persian_and_arabic_digits_are_accepted(self):
        """۱.۴۲.۱: کاربر با کیبورد فارسی «۴۸» می‌نویسد — نباید بی‌صدا به پیش‌فرض برگردد."""
        self.assertEqual(printing.parse_font_px("۴۸"), 48)
        self.assertEqual(printing.parse_font_px("٤٨"), 48)
        self.assertEqual(printing.parse_offset("۲٫۵"), 2.5)
        self.assertEqual(printing.parse_offset("-۳"), -3)
        self.assertEqual(printing.parse_offset("۱٫۵"), 1.5)
        self.assertEqual(printing.parse_offset("۱٬۵"), 15.0)   # «٬» جداکنندهٔ هزارگان است

    def test_normalize_digits_leaves_other_text(self):
        self.assertEqual(printing.normalize_digits(" فونت ۳۶px "), "فونت 36px")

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
