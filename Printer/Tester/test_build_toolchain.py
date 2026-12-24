# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ابزار ساخت — آیکون‌ساز و اسکریپت‌های bat روی ویندوز (۱.۶۶.۱۲۸)
# -------------------------------------------------------------------
"""چرا این تست‌ها هست؟

`Build-All.log` کاربر روی ویندوز دو شکست نشان داد که روی لینوکس دیده نمی‌شد:

1. `Build-Icon.py` در `resize_rgba` از `ImageMath.lambda_eval` با تقسیم اعشاری
   استفاده می‌کرد و روی Pillowِ نصب‌شدهٔ ویندوز با
   `TypeError: color must be int or single-element tuple` ساخت آیکون را می‌شکست.
2. `Check-Icon.py` برای چاپ جدول فارسی از `print` استفاده می‌کرد و کنسول
   ویندوز (cp1252) با `UnicodeEncodeError` می‌افتاد — یعنی ساخت با «آیکون سالم
   نیست» متوقف می‌شد، در حالی که آیکون سالم بود.

این تست‌ها همان دو شکست را بازتولید می‌کنند تا دیگر برنگردند.
"""
import importlib.util
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PRINTER = os.path.abspath(os.path.join(HERE, ".."))
PYTHON = sys.executable

BUILD_ICON = os.path.join(PRINTER, "Build-Icon.py")
CHECK_ICON = os.path.join(PRINTER, "Check-Icon.py")

BAT_FILES = ("Build-All.bat", "Build-Exe.bat", "Build-Binary.bat", "Build-Installer.bat",
             "Run.bat", "Run-UI.bat", "Reset-Admin.bat")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class TestIconResizeIsPortable(unittest.TestCase):
    """کوچک‌کردن آیکون نباید به نسخهٔ Pillow وابسته باشد."""

    def test_builder_does_not_use_imagemath(self):
        text = _read(BUILD_ICON)
        self.assertNotIn("from PIL import ImageMath", text)
        self.assertNotIn("ImageMath.lambda_eval(", text)

    def test_downscale_keeps_the_edge_color(self):
        try:
            from PIL import Image
        except Exception:
            self.skipTest("Pillow نصب نیست")
        module = _load("build_icon_resize", BUILD_ICON)
        # مربعِ قرمزِ مات روی پس‌زمینهٔ شفاف: بعد از کوچک‌شدن، لبه نباید
        # سفید/سیاه شود (نشانهٔ تقسیمِ اشتباه یا آلفای پیش‌ضرب‌نشده)
        source = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        for y in range(32, 224):
            for x in range(32, 224):
                source.putpixel((x, y), (220, 30, 40, 255))
        small = module.resize_rgba(source, 32)
        self.assertEqual(small.size, (32, 32))
        center = small.getpixel((16, 16))
        self.assertEqual(center[3], 255)
        self.assertGreaterEqual(center[0], 200, center)
        for x in range(32):
            for y in range(32):
                red, green, blue, alpha = small.getpixel((x, y))
                if alpha == 0:
                    continue
                # هر پیکسلِ نیمه‌شفافِ لبه باید همان قرمزی را داشته باشد، نه سفید
                self.assertGreater(red, green, f"({x},{y}) = {small.getpixel((x, y))}")
                self.assertGreater(red, blue, f"({x},{y}) = {small.getpixel((x, y))}")


class TestPersianOutputOnWindowsConsole(unittest.TestCase):
    """چاپِ فارسی باید با کنسول cp1252 ویندوز هم کار کند."""

    def _env(self):
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        env["PYTHONIOENCODING"] = "cp1252"     # همان چیزی که ویندوز می‌دهد
        return env

    def test_check_icon_script_survives_cp1252_console(self):
        result = subprocess.run([PYTHON, CHECK_ICON, "--no-preview"],
                                cwd=PRINTER, env=self._env(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0,
                         result.stderr.decode("utf-8", "replace")[-800:])
        output = result.stdout.decode("utf-8", "replace")
        self.assertIn("ICTPrinter.ico", output)

    def test_build_icon_script_survives_cp1252_console(self):
        result = subprocess.run([PYTHON, BUILD_ICON],
                                cwd=PRINTER, env=self._env(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0,
                         result.stderr.decode("utf-8", "replace")[-800:])

    def test_scripts_ask_for_utf8_stdout(self):
        for path in (CHECK_ICON, BUILD_ICON):
            text = _read(path)
            self.assertIn("reconfigure(encoding=\"utf-8\"", text, path)


class TestBuildBatsUseUtf8(unittest.TestCase):
    """همهٔ اسکریپت‌های bat که پایتون را صدا می‌زنند باید UTF-8 را روشن کنند."""

    def test_every_bat_sets_python_utf8(self):
        for name in BAT_FILES:
            path = os.path.join(PRINTER, name)
            self.assertTrue(os.path.isfile(path), path)
            text = _read(path)
            self.assertIn('set "PYTHONUTF8=1"', text, name)

    def test_build_all_keeps_its_log_redirection(self):
        text = _read(os.path.join(PRINTER, "Build-All.bat"))
        self.assertIn("Build-All.log", text)
        self.assertIn("chcp 65001", text)


if __name__ == "__main__":
    unittest.main()
