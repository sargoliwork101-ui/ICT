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

    def test_nothing_bleeds_to_the_icon_edge(self):
        """حاشیهٔ بیرونیِ آیکون باید کاملاً شفاف بماند.

        ۱.۶۶.۱۲۹: زمینهٔ سرمه‌ای حذف شد و آیکون حالا «گلیف + قابِ نازک» است.
        اگر هاله/سفیدیِ تصویر مادر یا خودِ قاب تا لبه برسد، در نوار وظیفه
        به‌شکل «کادرِ روشن دورِ آیکون» دیده می‌شود. پس حاشیهٔ ۳٪ شفاف می‌ماند.
        """
        for name in PNG_FILES:
            with Image.open(os.path.join(ASSETS, name)) as image:
                image = image.convert("RGBA")
                width, height = image.size
                margin = max(1, int(round(min(width, height) * 0.03)))
                for y in range(height):
                    for x in range(width):
                        if margin <= x < width - margin and margin <= y < height - margin:
                            continue
                        alpha = image.getpixel((x, y))[3]
                        self.assertLess(alpha, 24,
                                        f"{name}: حاشیهٔ آیکون شفاف نیست ({x},{y}) alpha={alpha}")

    def test_icon_has_no_filled_background(self):
        """خواستهٔ صاحب پروژه: «آیکون نباید زمینه داشته باشد».

        قدیم: کلِ مربعِ گردِ سرمه‌ای پر بود. حالا فقط گلیف و قابِ نازک می‌مانند؛
        پس بخشِ بزرگی از تصویر باید شفاف باشد و نقاطِ داخلِ قاب که گلیف آن‌جا
        نیست هم شفاف بمانند.
        """
        for name in PNG_FILES:
            with Image.open(os.path.join(ASSETS, name)) as image:
                image = image.convert("RGBA")
                width, height = image.size
                total = width * height
                opaque = 0
                for y in range(height):
                    for x in range(width):
                        if image.getpixel((x, y))[3] >= 200:
                            opaque += 1
                self.assertLess(opaque / float(total), 0.70,
                                f"{name}: {100 * opaque / total:.0f}٪ تصویر مات است — زمینه دارد")
                if width < 128:
                    continue      # در ۳۲/۶۴ پیکسل همهٔ پیکسل‌ها مرز و لبه‌اند
                # وسطِ هر ضلع، بین قاب (۶٫۵ تا ۱۱٪) و گلیف (از ۱۷٪ شروع می‌شود)
                points = [(int(width * 0.5), int(height * 0.14)),
                          (int(width * 0.5), int(height * 0.86)),
                          (int(width * 0.14), int(height * 0.5)),
                          (int(width * 0.86), int(height * 0.5))]
                for point in points:
                    self.assertLess(image.getpixel(point)[3], 8,
                                    f"{name}: نقطهٔ {point} شفاف نیست — زمینه دارد")

    def test_glyph_itself_is_solid(self):
        """خودِ گلیف (پرینتر سفید + تیک سبز) باید مات و رنگ‌دار باشد."""
        with Image.open(os.path.join(ASSETS, "icon-256.png")) as image:
            image = image.convert("RGBA")
            white = 0
            green = 0
            for y in range(image.height):
                for x in range(image.width):
                    red, green_value, blue, alpha = image.getpixel((x, y))
                    if alpha < 200:
                        continue
                    if min(red, green_value, blue) > 200:
                        white += 1
                    elif green_value - max(red, blue) > 30:
                        green += 1
            self.assertGreater(white, 2000, "پرینترِ سفید در آیکون دیده نمی‌شود")
            self.assertGreater(green, 60, "تیکِ سبز در آیکون دیده نمی‌شود")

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
            for needed in (16, 20, 24, 32, 40, 48, 64, 128, 256):
                self.assertIn(needed, sizes,
                              f"{os.path.basename(path)}: اندازهٔ {needed}px ندارد ({sorted(sizes)})")

    def test_no_white_pixel_touches_the_icon_edge(self):
        """خواستهٔ صاحب پروژه: «پیکسل‌های سفید کنارش» نباید باشد.

        هر لایهٔ .ico باز می‌شود و حلقهٔ بیرونی‌اش (ردیف/ستون اول و آخر) سنجیده
        می‌شود: هیچ پیکسلِ روشنِ مات نباید در لبه باشد. این همان چیزی است که در
        نوار وظیفه/میان‌بر به‌شکل «سفیدیِ گوشه و کنار» دیده می‌شد.
        """
        for path in ICO_FILES:
            for size, layer in ico_layers(path):
                with self.subTest(file=os.path.basename(path), size=size):
                    light = [point for point in edge_pixels(layer)
                             if point[3] > 40 and sum(point[:3]) / 3 > 150]
                    self.assertEqual(light, [],
                                     f"{os.path.basename(path)}@{size}px: {len(light)} پیکسل روشن روی لبه")

    def test_small_layers_show_the_neon_frame(self):
        """قابِ نئون در ۱۶/۲۰/۲۴ باید واقعاً دیده شود — نه مثل قبل محو و ناپیدا.

        ریشهٔ گلایهٔ صاحب پروژه: در نسخهٔ قبل این اندازه‌ها فقط کوچک‌شدهٔ تصویر
        ۱۰۲۴ بودند و قابِ ۱٫۵٪ در ۱۶ پیکسل به کسری از پیکسل می‌رسید؛ نتیجه یک
        لکهٔ سفید با قابِ ناپیدا. در نسخهٔ تازه قاب یک‌پیکسلیِ فیروزه‌ای کشیده
        می‌شود. اندازه‌گیریِ واقعی روی همان .ico: قبل ۰ و ۲ پیکسل قاب در ۱۶/۲۴،
        بعد ۴۸ و ۷۲ پیکسل. این‌جا همان سنجیده می‌شود.
        """
        for path in ICO_FILES:
            for size, layer in ico_layers(path):
                if size > 24:
                    continue
                with self.subTest(file=os.path.basename(path), size=size):
                    width, height = layer.size
                    frame = 0
                    for y in range(height):
                        for x in range(width):
                            red, green, blue, alpha = layer.getpixel((x, y))
                            if alpha > 100 and green > 140 and red < 110 and blue > 110:
                                frame += 1
                    ratio = frame / float(width * height)
                    self.assertGreaterEqual(
                        ratio, 0.08,
                        f"{size}px: قابِ نئون فقط {ratio:.0%} پیکسل‌هاست — محو شده است")

def ico_layers(path):
    """همهٔ لایه‌های یک .ico را به‌صورت [(اندازه, تصویر RGBA)] برمی‌گرداند."""
    import io as _io
    import struct
    with open(path, "rb") as handle:
        data = handle.read()
    _reserved, _kind, count = struct.unpack("<HHH", data[:6])
    layers = []
    for index in range(count):
        start = 6 + index * 16
        width, height, _c, _r, _p, _b, size, offset = struct.unpack(
            "<BBBBHHII", data[start:start + 16])
        payload = data[offset:offset + size]
        if payload[:4] == b"\x89PNG":
            layers.append((width or 256, Image.open(_io.BytesIO(payload)).convert("RGBA")))
            continue
        header = struct.unpack("<IiiHHIIiiII", payload[:40])
        bitmap_w, bitmap_h = header[1], header[2] // 2
        pixels = payload[40:40 + bitmap_w * bitmap_h * 4]
        image = Image.frombytes("RGBA", (bitmap_w, bitmap_h), bytes(pixels), "raw", "BGRA")
        layers.append((bitmap_w, image.transpose(Image.FLIP_TOP_BOTTOM)))
    return layers


def glyph_box(image):
    """کادر گلیفِ سفید/بی‌رنگِ داخل آیکون — (چپ, بالا, راست, پایین) یا None."""
    width, height = image.size
    left = top = None
    right = bottom = -1
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = image.getpixel((x, y))
            if alpha > 100 and min(red, green, blue) > 150 \
                    and (max(red, green, blue) - min(red, green, blue)) < 45:
                left = x if left is None else min(left, x)
                top = y if top is None else min(top, y)
                right = max(right, x)
                bottom = max(bottom, y)
    if left is None:
        return None
    return left, top, right + 1, bottom + 1


def edge_pixels(image):
    width, height = image.size
    points = [image.getpixel((x, 0)) for x in range(width)]
    points += [image.getpixel((x, height - 1)) for x in range(width)]
    points += [image.getpixel((0, y)) for y in range(height)]
    points += [image.getpixel((width - 1, y)) for y in range(height)]
    return points



class TestIconBuildPipeline(unittest.TestCase):
    """۱.۶۶.۱۲۷: exe هرگز نباید با آیکونِ کهنه ساخته شود.

    ریشهٔ «آیکونِ مربع‌سفید روی دسکتاپ» این بود که فایلِ `.ico` قدیمی در exe
    می‌نشست. این‌جا سه چیز سنجیده می‌شود: تصویر مادر جدا و دست‌نخورده است،
    `Build-Icon.py` بازتولیدپذیر است (دو اجرا = یک خروجی)، و `Build-Exe.bat`
    قبل از PyInstaller آیکون را می‌سازد و بررسی می‌کند.
    """

    def setUp(self):
        self.source = os.path.join(ASSETS, "icon-source-1024.png")
        self.builder = os.path.abspath(os.path.join(HERE, "..", "Build-Icon.py"))
        self.checker = os.path.abspath(os.path.join(HERE, "..", "Check-Icon.py"))
        self.bat = os.path.abspath(os.path.join(HERE, "..", "Build-Exe.bat"))

    def test_source_artwork_is_kept_apart_from_the_output(self):
        self.assertTrue(os.path.isfile(self.source), self.source)
        with Image.open(self.source) as source:
            source = source.convert("RGBA")
            # تصویر مادر همان چیزی است که کاربر داده: پس‌زمینهٔ سفیدِ مات
            self.assertEqual(source.getpixel((0, 0))[3], 255)
            self.assertGreater(sum(source.getpixel((0, 0))[:3]) / 3, 200)
        with Image.open(os.path.join(ASSETS, "icon-1024.png")) as output:
            output = output.convert("RGBA")
            self.assertEqual(output.getpixel((0, 0))[3], 0, "خروجی باید گوشهٔ شفاف داشته باشد")

    def test_build_is_reproducible(self):
        """اجرای دوبارهٔ سازنده نباید آیکون را کوچک‌تر/تیره‌تر کند."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_icon", self.builder)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with Image.open(os.path.join(ASSETS, "icon-256.png")) as current:
            before = current.convert("RGBA").tobytes()
        module.main()
        with Image.open(os.path.join(ASSETS, "icon-256.png")) as after_image:
            after = after_image.convert("RGBA").tobytes()
        self.assertEqual(before, after, "خروجی دو اجرای Build-Icon.py یکسان نیست")

    def test_checker_accepts_the_shipped_icon(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_icon", self.checker)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        problems, rows = module.check_icon(module.TARGET)
        self.assertEqual(problems, [], "Check-Icon.py ایراد آیکون را گزارش کرد")
        self.assertEqual(len(rows), 9, "همهٔ ۹ لایه باید بررسی شوند")

    def test_build_exe_regenerates_and_verifies_the_icon_first(self):
        with open(self.bat, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("python Build-Icon.py", text)
        self.assertIn("python Check-Icon.py", text)
        build_at = text.index("PyInstaller --noconfirm --clean")
        self.assertLess(text.index("python Build-Icon.py"), build_at,
                        "آیکون باید قبل از ساخت exe بازتولید شود")
        self.assertLess(text.index("python Check-Icon.py"), build_at,
                        "بررسی آیکون باید قبل از ساخت exe انجام شود")


class TestIconCacheRefresh(unittest.TestCase):
    """«نصب کردم و آیکون قدیمی برگشت» — ویندوز حافظهٔ آیکون را نگه می‌دارد."""

    def setUp(self):
        self.path = os.path.abspath(os.path.join(HERE, "..", "Refresh-Icon-Cache.bat"))
        self.assertTrue(os.path.isfile(self.path), self.path)
        with open(self.path, encoding="utf-8") as handle:
            self.text = handle.read().lower()

    def test_clears_the_windows_icon_cache(self):
        self.assertIn("iconcache", self.text)
        self.assertIn("iconcache.db", self.text)
        self.assertIn('del /a /f /q', self.text)

    def test_restarts_explorer_and_rebuilds_the_cache(self):
        self.assertIn("taskkill /f /im explorer.exe", self.text)
        self.assertIn("ie4uinit.exe -show", self.text)
        self.assertIn("start \"\" explorer.exe", self.text)

    def test_tells_the_user_about_pinned_shortcuts(self):
        self.assertIn("unpin", self.text)
        self.assertIn("pin", self.text)

if __name__ == "__main__":
    unittest.main()