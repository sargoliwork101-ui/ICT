# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست آیکون برنامه — گوشه‌های سفید نباید وجود داشته باشد (۱.۶۶.۱۲۱)
# -------------------------------------------------------------------
"""خواستهٔ صاحب پروژه: «این فضای سفید گوشهٔ آیکون رو بردار؛ الآن الکی سفید دیده می‌شود.»

آیکون برنامه از یک مربع گردِ آبی روی پس‌زمینهٔ **سفید** ساخته شده بود؛ در نوار
وظیفه و روی میزکار، آن چهار گوشهٔ سفید به‌شکل یک قاب سفید دیده می‌شد. حالا
پس‌زمینه در همهٔ فایل‌های آیکون **شفاف** است و شکل فقط همان مربع گرد است.
"""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.abspath(os.path.join(HERE, "..", "Assets"))
UI = os.path.abspath(os.path.join(HERE, "..", "ui"))

try:
    from PIL import Image
    _HAS_PIL = True
except Exception:                # pillow نصب نیست → تست رد می‌شود (حذف نمی‌شود)
    _HAS_PIL = False

PNG_FILES = ("icon-1024.png", "icon-256.png", "icon-64.png", "icon-32.png")
ICO_FILES = (os.path.join(ASSETS, "ICTPrinter.ico"),)   # تنها آیکونی که exe/پنجره می‌خوانند


@unittest.skipUnless(_HAS_PIL, "Pillow نصب نیست")
class TestIconCorners(unittest.TestCase):
    def test_png_corners_are_transparent(self):
        for name in PNG_FILES:
            path = os.path.join(ASSETS, name)
            self.assertTrue(os.path.isfile(path), path)
            with Image.open(path) as image:
                self.assertEqual(image.mode, "RGBA", f"{name} آلفا ندارد")
                width, height = image.size
                corners = [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)]
                for point in corners:
                    alpha = image.getpixel(point)[3]
                    self.assertLess(alpha, 24, f"{name}: گوشهٔ {point} سفید/تاریک مانده (alpha={alpha})")

    def test_icon_itself_is_still_opaque(self):
        with Image.open(os.path.join(ASSETS, "icon-256.png")) as image:
            middle = image.getpixel((128, 128))
            self.assertEqual(middle[3], 255, "وسط آیکون نباید شفاف باشد")
            self.assertGreater(sum(middle[:3]), 0, "وسط آیکون خالی است")

    def test_favicon_of_the_window_has_no_white_corners(self):
        path = os.path.join(UI, "favicon.png")
        self.assertTrue(os.path.isfile(path), path)
        with Image.open(path) as image:
            image = image.convert("RGBA")
            self.assertLess(image.getpixel((0, 0))[3], 24)

    def test_windows_icon_contains_all_sizes(self):
        for path in ICO_FILES:
            self.assertTrue(os.path.isfile(path), path)
            with Image.open(path) as icon:
                sizes = {size[0] for size in (icon.info.get("sizes") or {icon.size})}
            for needed in (16, 32, 48, 256):
                self.assertIn(needed, sizes,
                              f"{os.path.basename(path)}: اندازهٔ {needed}px ندارد ({sorted(sizes)})")

    def test_windows_icon_has_no_white_corners(self):
        for path in ICO_FILES:
            with Image.open(path) as icon:
                image = icon.convert("RGBA")
                self.assertEqual(image.size, (256, 256), os.path.basename(path))
                alpha = image.getpixel((0, 0))[3]
                self.assertLess(alpha, 24,
                                f"{os.path.basename(path)}: گوشهٔ آیکون شفاف نیست (alpha={alpha})")


if __name__ == "__main__":
    unittest.main()
