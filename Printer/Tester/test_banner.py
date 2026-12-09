# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست سربرگ (بنر) — متن «چاپ خودکار نتیجهٔ تست ICT» نباید زیر کادر بیفتد
# Version: 1.28.5
# -------------------------------------------------------------------
"""تست قابل‌دیده‌بودن زیرنویس سربرگ.

**گزارش صاحب پروژه:** «این متن میره زیر کادر باید سربرگشو بزرگتر کنی تا دیده بشه
— چاپ خودکار نتیجهٔ تست ICT».

**ریشه:** بنر با `height=64` و `pack_propagate(False)` قفل شده بود؛ داخلش دو
برچسب (نام برنامه ۱۷pt + زیرنویس ۸pt) جمع می‌شدند و با هم ۶۴px نمی‌شدند.
زیرنویس با فونت **۸** هم عملاً ریز و کم‌کنتراست بود (`BANNER_SUB` روی `BANNER`).

این تست‌ها قفل می‌کنند:
  ۱) ارتفاع بنر فقط ۶۴px نباشد (جا برای دو خط بزرگ‌تر).
  ۲) زیرنویس با فونت ۸ ساخته نشود (حداقل ۱۰).
  ۳) زیرنویس از پالت `BANNER_SUB` رنگ بگیرد (کنتراست AA — تست‌شده در test_theme).
  ۴) ارتفاع بنر با ارتفاع لازمِ برچسب‌ها هم‌خوان باشد (نه کمتر).
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import helpers  # noqa: F401,E402

APP_FILE = os.path.join(HERE, "..", "Code", "printer_app.py")


def _banner_source():
    """متن تابع `_build_banner` را از فایل منبع برمی‌گرداند (بدون اجرای tkinter)."""
    with open(APP_FILE, encoding="utf-8") as fh:
        source = fh.read()
    start = source.index("def _build_banner")
    end = source.index("def _build_statusbar", start)
    return source[start:end]


class TestBannerSubtitleVisible(unittest.TestCase):
    def test_banner_taller_than_64(self):
        """ارتفاع ثابت ۶۴px برای دو خط بزرگ‌شده کافی نیست."""
        source = _banner_source()
        match = re.search(r"banner\s*=\s*tk\.Frame\([^)]*height=(\d+)", source, re.S)
        self.assertIsNotNone(match, "ارتفاع بنر پیدا نشد")
        self.assertGreater(int(match.group(1)), 64,
                           "ارتفاع بنر باید بیشتر از ۶۴px باشد تا زیرنویس دیده شود")

    def test_subtitle_font_not_tiny(self):
        """زیرنویس نباید فونت ۸ داشته باشد (عملاً ناخوانا)."""
        source = _banner_source()
        # برچسبی که متن زیرنویس را نشان می‌دهد
        self.assertIn("چاپ خودکار نتیجهٔ تست ICT", source)
        matches = re.findall(r"font=\(\"Vazirmatn\",\s*(\d+)[^\"]*\)", source)
        self.assertTrue(matches, "هیچ فونتی در بنر پیدا نشد")
        smallest = min(int(size) for size in matches)
        self.assertGreaterEqual(smallest, 10,
                                f"کوچک‌ترین فونت بنر {smallest} است؛ باید ≥۱۰ باشد")

    def test_subtitle_uses_palette_color(self):
        """زیرنویس باید از BANNER_SUB پالت رنگ بگیرد (نه رنگ هاردکد)."""
        source = _banner_source()
        self.assertIn('_P["BANNER_SUB"]', source)

    def test_banner_height_not_smaller_than_content(self):
        """مجموع ارتفاع لازم برچسب‌ها (با padding) نباید از ارتفاع بنر بیشتر باشد."""
        source = _banner_source()
        height = int(re.search(r"height=(\d+)", source).group(1))
        sizes = [int(s) for s in re.findall(r"font=\(\"Vazirmatn\",\s*(\d+)", source)]
        # تقریب محافظه‌کارانه: هر پوینت ≈ ۱٫۷px + ۱۰px padding هر طرف
        needed = sum(int(size * 1.7) + 10 for size in sizes[:2])
        self.assertGreaterEqual(height, needed,
                                f"ارتفاع بنر {height}px برای محتوای {needed}px کم است")

    def test_title_and_subtitle_both_present(self):
        source = _banner_source()
        self.assertIn("ICT Printer", source)
        self.assertIn("چاپ خودکار نتیجهٔ تست ICT", source)


if __name__ == "__main__":
    unittest.main()
