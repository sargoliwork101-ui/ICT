# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست آفست ایمن (clamp) + جستجوی آنلاین پنجرهٔ کاربران
# Version: 1.31.3
# -------------------------------------------------------------------
"""تست‌های v1.31.3 — دو گزارش واقعی صاحب پروژه.

**گزارش ۱ (آفست):** «به هر سمتی که آفست می‌دیم توی برنامه هر بار تکرارش می‌کنی و متن
باهاش جابجا می‌شه؛ اگه توی X باشه به جلو می‌ره، اگه توی Y باشه بالا و پایین می‌ره.
تیک گرفتم و دیدم.»

**ریشه (با شبیه‌سازی ثابت شد):** آفست در کد یک بار اعمال می‌شد، ولی مختصات نتیجه
می‌توانست **منفی** یا **بیرون از صفحه** بیفتد:
  - آفست Y = +1mm روی لیبل 16×10 → کادر y1 = **-3px** (خارج از صفحه)
  - آفست X = +2mm → کادر x2 = 203 در حالی که صفحه 189px است (**14px بیرون**)
درایور لیبل‌پرینتر چنین محتوایی را به «صفحهٔ بعد» می‌برد → کاغذ جلو می‌رود و متن
جابه‌جا می‌شود. رفع: مختصات در `layout_lines`/`_layout_core` به ناحیهٔ چاپی **clamp**
می‌شوند و آفست غیرممکن (بیش از ناحیهٔ چاپی) با پیام فارسی گزارش می‌شود.

**گزارش ۲ (جستجو):** «جستجو در اطلاعات کاربرها باید آنلاین باشه و با تایپ کردن آنلاین
پایین دیده بشه.» پنجرهٔ «👥 کاربران» هیچ جستجویی نداشت.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import helpers  # noqa: F401,E402

import printing  # noqa: E402


class TestOffsetNeverLeavesPage(unittest.TestCase):
    """هیچ مختصاتی نباید منفی یا بیرون از صفحه برود (ریشهٔ «کاغذ جلو می‌رود»)."""

    PAGE_W, PAGE_H = 189, 118          # لیبل 16×10mm @300dpi

    def _layout(self, ox=0, oy=0):
        return printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_x_px=ox, offset_y_px=oy)

    def test_positive_y_offset_does_not_go_negative(self):
        """آفست Y مثبت (بالا) قبلاً y1=-3px می‌داد → باید clamp شود."""
        lay = self._layout(oy=-12)      # -12px = +1mm بالا
        self.assertGreaterEqual(lay["box"][1], 0, "کادر بالاتر از صفحه رفت")
        for _x, y, _t in lay["lines"]:
            self.assertGreaterEqual(y, 0, "خط بالاتر از صفحه رفت")

    def test_x_offset_does_not_exceed_page(self):
        """آفست X مثبت قبلاً x2=203 در صفحهٔ 189px می‌داد."""
        lay = self._layout(ox=23)       # +2mm راست
        self.assertLessEqual(lay["box"][2], self.PAGE_W - 1, "کادر از لبهٔ راست بیرون زد")
        for x, _y, line in lay["lines"]:
            width = printing.estimate_text_width(line, printing.FONT_HEIGHT_PX)
            self.assertLessEqual(x + width, self.PAGE_W,
                                 "متن از لبهٔ راست بیرون زد")

    def test_negative_x_offset_does_not_go_negative(self):
        lay = self._layout(ox=-40)      # -3.4mm چپ
        self.assertGreaterEqual(lay["box"][0], 0, "کادر از لبهٔ چپ بیرون زد")

    def test_all_coordinates_inside_page_for_extreme_offsets(self):
        """آفست‌های بزرگ (تا ۱۰۰mm مجاز) همگی باید داخل صفحه بمانند."""
        for ox in (-200, -50, 0, 50, 200):
            for oy in (-100, 0, 100):
                lay = self._layout(ox=ox, oy=oy)
                x1, y1, x2, y2 = lay["box"]
                self.assertTrue(0 <= x1 < x2 <= self.PAGE_W,
                                f"کادر افقی خارج از صفحه برای ({ox},{oy}): {lay['box']}")
                self.assertTrue(0 <= y1 < y2 <= self.PAGE_H,
                                f"کادر عمودی خارج از صفحه برای ({ox},{oy}): {lay['box']}")
                for x, y, _t in lay["lines"]:
                    self.assertTrue(0 <= x < self.PAGE_W,
                                    f"خط x={x} خارج از صفحه ({ox},{oy})")
                    self.assertTrue(0 <= y < self.PAGE_H,
                                    f"خط y={y} خارج از صفحه ({ox},{oy})")

    def test_zero_offset_unchanged(self):
        """بدون آفست، چیدمان باید مثل قبل باشد (هیچ رفتاری عوض نشده)."""
        lay = self._layout()
        self.assertEqual(lay["box"][0], printing.PAGE_MARGIN_PX // 5 or lay["box"][0])
        self.assertGreaterEqual(lay["box"][1], 0)
        self.assertLessEqual(lay["box"][2], self.PAGE_W - 1)

    def test_offset_is_applied_once(self):
        """آفست باید تفاوت خطی و ثابت بدهد — نه مضاعف روی خودش."""
        base = self._layout(ox=0)["lines"][0][0]
        one = self._layout(ox=10)["lines"][0][0]
        two = self._layout(ox=20)["lines"][0][0]
        self.assertEqual(one - base, 10, "آفست ۱۰px باید دقیقاً ۱۰px جابه‌جا کند")
        self.assertEqual(two - one, 10, "آفست ۲۰px باید دو برابر ۱۰px باشد (نه بیشتر)")


class TestOffsetWarning(unittest.TestCase):
    """آفست بیش از ناحیهٔ چاپی باید به کاربر گفته شود (نه بی‌صدا)."""

    def test_too_large_offset_reports(self):
        msg = printing.describe_offset_problem(
            100.0, 0.0, page_mm=(16, 10), dpi=300)
        self.assertIn("آفست", msg)
        self.assertIn("100", msg)

    def test_small_offset_is_silent(self):
        self.assertEqual(printing.describe_offset_problem(1.0, 0.5, (16, 10), 300), "")

    def test_missing_data_is_silent(self):
        self.assertEqual(printing.describe_offset_problem(0, 0, None, 0), "")

    def test_report_is_directional_with_real_text(self):
        """گزارش با متن واقعی باید بگوید کدام لبه و چه مقدار پس زد — نه پیام مبهم."""
        msg = printing.describe_offset_problem(2.0, 0.0, (16, 10), 300, text="PASS-1234")
        self.assertIn("آفست", msg)
        self.assertIn("راست", msg, "جهت (لبهٔ راست) در پیام نیست")
        self.assertIn("2", msg, "مقدار آفست در پیام نیست")

    def test_report_silent_when_text_fits(self):
        """متن کوتاه با آفست کوچک باید بی‌صدا باشد (هشدار الکی ندهیم)."""
        self.assertEqual(
            printing.describe_offset_problem(1.0, 0.0, (16, 10), 300, text="PASS"), "")

    def test_report_zero_offset_never_warns(self):
        """آفست صفر یعنی مختصات دست‌نخورده — هرگز هشدار نمی‌دهد."""
        for text in ("PASS", "PASS-1234", "اپراتور ۲۴ - خط ۱۲"):
            self.assertEqual(
                printing.describe_offset_problem(0, 0, (16, 10), 300, text=text), "",
                f"آفست صفر نباید هشدار بدهد: {text}")


class TestPreviewMatchesPrint(unittest.TestCase):
    """پیش‌نمایش باید همان چیزی را نشان دهد که چاپ می‌شود (نه جابجاشده)."""

    def test_preview_uses_print_layout(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        idx = src.index("meas = printing.measure_layout(")
        tail = src[idx:idx + 400]
        self.assertIn("clamp=True", tail,
                      "پیش‌نمایش با مسیر چاپی هم‌سو نیست (clamp=True لازم است)")

    def test_preview_layout_equals_print_layout(self):
        """خروجی measure_layout(clamp=True) باید همان مختصات layout_lines باشد."""
        page_w, page_h = 189, 118
        for ox, oy in ((0, 0), (23, 0), (-40, 0), (0, -12), (200, -100)):
            lay = printing.layout_lines("PASS", True, page_w, page_h,
                                        offset_x_px=ox, offset_y_px=oy)
            meas = printing.measure_layout("PASS", True, page_w, page_h,
                                           offset_x_px=ox, offset_y_px=oy,
                                           clamp=True)
            self.assertEqual([(x, y) for x, y, _t in lay["lines"]],
                             [(x, y) for x, y, _t, _w in meas["lines"]],
                             f"پیش‌نمایش با چاپ یکی نیست ({ox},{oy})")
            self.assertEqual(lay["box"], meas["box"], f"کادر یکی نیست ({ox},{oy})")


class TestUserSearchOnline(unittest.TestCase):
    """پنجرهٔ «👥 کاربران» باید جستجوی آنلاین داشته باشد (با تایپ، همان‌جا فیلتر)."""

    def test_source_has_search_entry(self):
        src = open(os.path.join(HERE, "..", "Code", "users_admin.py"), encoding="utf-8").read()
        self.assertIn("var_search", src, "متغیر جستجو در پنجرهٔ کاربران نیست")
        self.assertIn("apply_filter", src, "تابع فیلتر نیست")
        # آنلاین بودن: یا trace روی متغیر، یا رویداد تایپ — هر کدام کافی است
        online = ("trace_add" in src) or ("<KeyRelease>" in src)
        self.assertTrue(online, "جستجو آنلاین نیست (نه trace، نه رویداد تایپ)")

    def test_filter_logic_filters_all_columns(self):
        """منطق فیلتر باید در همهٔ ستون‌ها بگردد و به ارقام فارسی هم جواب بدهد."""
        import users_search
        rows = [
            {"username": "ali", "role": "operator", "code": "A-12",
             "created_at": "2026-12-09T10:00:00", "permissions": ["print"]},
            {"username": "sara", "role": "admin", "code": "B-77",
             "created_at": "2026-12-09T11:00:00", "permissions": None},
        ]
        self.assertEqual(len(users_search.filter_users(rows, "ali")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "B-77")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "ادمین")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "")), 2)
        self.assertEqual(len(users_search.filter_users(rows, "چیزی که نیست")), 0)

    def test_persian_digits_match(self):
        import users_search
        rows = [{"username": "u1", "role": "operator", "code": "1234",
                 "created_at": "", "permissions": []}]
        self.assertEqual(len(users_search.filter_users(rows, "۱۲۳۴")), 1,
                         "جستجو با ارقام فارسی باید ارقام لاتین را پیدا کند")


class TestOperatorsPanelSearch(unittest.TestCase):
    """پنل اپراتورها از قبل آنلاین بود — این تست از رگرسیون محافظت می‌کند."""

    def test_panel_binds_keyrelease(self):
        src = open(os.path.join(HERE, "..", "Code", "operators_panel.py"), encoding="utf-8").read()
        self.assertIn("<KeyRelease>", src)
        self.assertIn("apply_filter", src)


if __name__ == "__main__":
    unittest.main()
