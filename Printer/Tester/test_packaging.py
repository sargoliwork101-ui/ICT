# -*- coding: utf-8 -*-
"""۱.۴۸.۰ — «یک فایل bat بده که exe را بسازد، و آیکون مرتب برای برنامه».

چون PyInstaller و ویندوز در محیط تست نیست، خودِ exe ساخته نمی‌شود؛ ولی همهٔ
قطعه‌های لازم بررسی می‌شوند:
  - `Build-Exe.bat` هست و دقیقاً همین spec را اجرا می‌کند (با نصب PyInstaller)
  - `Packaging/ICTPrinter.spec` رابط و فونت‌ها و آیکون را در تک‌فایل بسته‌بندی می‌کند
  - `Assets/ICTPrinter.ico` یک فایل ico واقعی با همهٔ اندازه‌های ویندوز است
  - برنامه هم همان آیکون را روی پنجره‌های Tk می‌گذارد
  - مسیر فایل‌ها در حالت exe (`sys._MEIPASS`) درست حل می‌شود
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

ROOT = helpers.REPO_ROOT                       # پوشهٔ Printer/
SPEC = os.path.join(ROOT, "Packaging", "ICTPrinter.spec")
BAT = os.path.join(ROOT, "Build-Exe.bat")
ICO = os.path.join(ROOT, "Assets", "ICTPrinter.ico")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def ico_entries(path):
    """سرفصل ICO را می‌خواند و [(عرض، ارتفاع، بایت‌های داده)] برمی‌گرداند."""
    with open(path, "rb") as fh:
        data = fh.read()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert reserved == 0 and kind == 1, "این فایل ico معتبر نیست"
    out = []
    for index in range(count):
        start = 6 + index * 16
        width, height, _colors, _res, _planes, _bits, size, offset = struct.unpack(
            "<BBBBHHII", data[start:start + 16])
        out.append((width or 256, height or 256, data[offset:offset + size]))
    return out


class TestBuildScript(unittest.TestCase):
    def test_bat_exists_and_builds_the_spec(self):
        self.assertTrue(os.path.isfile(BAT))
        text = read(BAT)
        self.assertIn('python -m PyInstaller --noconfirm --clean "Packaging\\ICTPrinter.spec"',
                      text)
        self.assertIn("dist\\ICTPrinter.exe", text)

    def test_bat_checks_python_and_installs_pyinstaller(self):
        text = read(BAT)
        self.assertIn("where python", text)
        self.assertIn("python -m pip install pyinstaller", text)
        self.assertIn("import PyInstaller", text)
        # ویندوزی و فارسی: کدپیج UTF-8 و پیام‌های فارسی
        self.assertIn("chcp 65001", text)
        self.assertIn("ساخت انجام نشد", text)

    def test_bat_reports_the_onefile_output(self):
        # ۱.۵۵.۰: خروجی تک‌فایل است؛ پیام و دستورِ «کپی کل پوشه» نباید برگردد
        text = read(BAT)
        self.assertIn("dist\\ICTPrinter.exe", text)
        self.assertNotIn("dist\\ICTPrinter\\ICTPrinter.exe", text)
        self.assertNotIn("کل پوشهٔ dist\\ICTPrinter را کپی کنید", text)
    def test_bat_describes_single_file_output(self):
        self.assertIn("تک‌فایل", read(BAT))
        self.assertIn("dist\\ICTPrinter.exe", read(BAT))

    def test_all_build_dependencies_are_verified_and_fail_closed(self):
        text = read(BAT)
        for command in ('import PyInstaller', 'import segno', 'import webview',
                        'from PIL import Image, ImageDraw, ImageFont, ImageWin',
                        'import win32print, win32ui, win32con, win32api, pywintypes', 'import clr'):
            self.assertIn(command, text)
        self.assertIn('python -m pip install pillow %PIP_EXTRA%', text)
        self.assertIn('python -m pip install %PIP_EXTRA% -r "requirements-ui.txt"', text)
        self.assertIn('python -m pip install %PIP_EXTRA% pywin32', text)
        self.assertIn('python -m pip install pythonnet %PIP_EXTRA%', text)
        import re
        for package in ('pyinstaller %PIP_EXTRA%', 'segno %PIP_EXTRA%',
                        '%PIP_EXTRA% -r "requirements-ui.txt"', 'pillow %PIP_EXTRA%',
                        '%PIP_EXTRA% pywin32', 'pythonnet %PIP_EXTRA%'):
            self.assertRegex(text, re.escape('python -m pip install ' + package)
                             + r'\s+if errorlevel 1 goto :dependency_error')
        self.assertGreaterEqual(text.count('goto :dependency_error'), 8)
        self.assertIn(':dependency_error', text)
        self.assertIn('if not exist "dist\\ICTPrinter.exe"', text)

    def test_spec_is_single_file_with_webview2_and_image_modules(self):
        spec = read(SPEC)
        self.assertIn('"webview.platforms.edgechromium"', spec)
        self.assertIn('"PIL.ImageWin"', spec)
        self.assertNotIn('COLLECT(', spec)
        self.assertIn('a.binaries,', spec)
        self.assertIn('a.datas,', spec)

class TestSpecFile(unittest.TestCase):
    def setUp(self):
        self.spec = read(SPEC)

    def test_entry_point_is_the_webview_launcher(self):
        self.assertIn('os.path.join(CODE, "ui_launcher.py")', self.spec)
        self.assertIn("pathex=[CODE]", self.spec)

    def test_ui_and_assets_are_bundled(self):
        self.assertIn("datas=[(UI, \"ui\"), (ASSETS, \"Assets\")]", self.spec)
        self.assertIn('UI = os.path.join(HERE, "ui")', self.spec)
        self.assertIn('ASSETS = os.path.join(HERE, "Assets")', self.spec)

    def test_windows_print_modules_are_hidden_imports(self):
        for name in ("win32print", "win32ui", "pywintypes", "webview"):
            self.assertIn(f'"{name}"', self.spec)

    def test_icon_and_windowed_mode(self):
        self.assertIn("icon=ICON", self.spec)
        self.assertIn("console=False", self.spec)
        self.assertIn('name="ICTPrinter"', self.spec)

    def test_spec_collects_real_app_assets_in_single_file(self):
        captured = {}
        def analysis(scripts, **kwargs):
            captured['analysis'] = (scripts, kwargs)
            return type('BuildAnalysis', (), {'pure': [], 'scripts': [], 'binaries': [], 'datas': []})()
        def exe(*args, **kwargs):
            captured['exe'] = (args, kwargs)
            return object()
        namespace = {'SPECPATH': os.path.dirname(SPEC), 'Analysis': analysis,
                     'PYZ': lambda pure: object(), 'EXE': exe}
        exec(compile(self.spec, SPEC, 'exec'), namespace)
        scripts, options = captured['analysis']
        self.assertTrue(os.path.isfile(scripts[0]))
        self.assertEqual(os.path.basename(scripts[0]), 'ui_launcher.py')
        self.assertEqual({dest for _, dest in options['datas']}, {'ui', 'Assets'})
        for source, _ in options['datas']:
            self.assertTrue(os.path.isdir(source), source)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, 'ui', 'index.html')))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, 'Assets', 'fonts', 'Vazirmatn-Regular.ttf')))
        self.assertIn('webview.platforms.edgechromium', options['hiddenimports'])
        self.assertIn('PIL.ImageWin', options['hiddenimports'])
        self.assertFalse(captured['exe'][1]['console'])
        self.assertEqual(captured['exe'][1]['name'], 'ICTPrinter')

    def test_heavy_modules_are_excluded(self):
        for name in ("matplotlib", "numpy", "pandas"):
            self.assertIn(f'"{name}"', self.spec)


class TestAppIcon(unittest.TestCase):
    def test_ico_file_exists_and_is_valid(self):
        self.assertTrue(os.path.isfile(ICO), "Assets/ICTPrinter.ico ساخته نشده است")
        entries = ico_entries(ICO)
        sizes = {min(width, height) for width, height, _payload in entries}
        # اندازه‌های استاندارد ویندوز: نوار وظیفه، منوی شروع و نمایش بزرگ
        for needed in (16, 32, 48, 256):
            self.assertIn(needed, sizes, f"اندازهٔ {needed}px در آیکون نیست")
        self.assertGreaterEqual(len(entries), 4)

    def test_every_layer_has_data(self):
        for width, height, payload in ico_entries(ICO):
            self.assertTrue(payload, f"لایهٔ {width}×{height} خالی است")
            # هر لایه یا PNG است یا BMP؛ هر دو با امضای مشخص شروع می‌شوند
            self.assertTrue(payload.startswith(b"\x89PNG") or payload.startswith(b"\x28"),
                            f"دادهٔ لایهٔ {width}×{height} ناشناخته است")

    def test_source_png_stays_in_the_repo(self):
        """PNG اصلی می‌ماند تا آیکون بعداً دوباره ساخته شود."""
        png = os.path.join(ROOT, "Assets", "icon-1024.png")
        self.assertTrue(os.path.isfile(png))
        with open(png, "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")


class TestIconIsApplied(unittest.TestCase):
    def test_config_points_to_the_icon(self):
        import config
        self.assertTrue(config.ICON_PATH.endswith(os.path.join("Assets", "ICTPrinter.ico")))
        self.assertEqual(config.ICON_PATH, os.path.join(config.BUNDLE_DIR, "Assets",
                                                       "ICTPrinter.ico"))

    def test_theme_helper_is_safe_and_used(self):
        import theme
        self.assertTrue(callable(theme.apply_app_icon))

        class FakeWindow:
            called = False

            def iconbitmap(self, **kwargs):
                FakeWindow.called = True

        theme.apply_app_icon(FakeWindow())
        self.assertTrue(FakeWindow.called)

        class BrokenWindow:
            def iconbitmap(self, **kwargs):
                raise RuntimeError("بدون ویندوز")

        self.assertEqual(theme.apply_app_icon(BrokenWindow()), "")

    def test_windows_get_the_icon(self):
        self.assertIn("theme.apply_app_icon(root)", read(os.path.join(helpers.CODE_DIR,
                                                                     "printer_app.py")))
        self.assertIn("theme.apply_app_icon(win)", read(os.path.join(helpers.CODE_DIR,
                                                                    "login.py")))
        self.assertIn("theme.set_app_user_model_id()", read(os.path.join(helpers.CODE_DIR,
                                                                         "printer_app.py")))
        self.assertIn("theme.set_app_user_model_id()", read(os.path.join(helpers.CODE_DIR,
                                                                         "login.py")))

    def test_small_ico_layers_are_bmp_dib_for_tk_and_win32(self):
        for width, height, payload in ico_entries(ICO):
            if min(width, height) <= 48:
                self.assertTrue(payload.startswith(b"\x28\x00\x00\x00"),
                                f"لایهٔ {width}×{height} باید BMP/DIB باشد")

    def test_webview_launcher_applies_window_icon_and_app_id(self):
        from unittest import mock
        import ui_launcher
        self.assertTrue(os.path.isfile(ui_launcher.ICON_PATH))
        self.assertTrue(ui_launcher.ICON_PATH.endswith(os.path.join("Assets", "ICTPrinter.ico")))
        self.assertTrue(callable(ui_launcher._set_windows_app_id))
        self.assertTrue(callable(ui_launcher._apply_native_window_icon))

        class FakeEvent:
            def __init__(self):
                self.handlers = []

            def __iadd__(self, fn):
                self.handlers.append(fn)
                return self

        class FakeWindow:
            def __init__(self):
                self.events = type("Events", (), {
                    "shown": FakeEvent(), "loaded": FakeEvent(), "closed": FakeEvent()})()

        fake_win = FakeWindow()
        fake_webview = mock.Mock()
        fake_webview.create_window.return_value = fake_win
        fake_api = mock.Mock()
        built = ui_launcher.build_window(fake_webview, api=fake_api)
        self.assertIs(built, fake_win)
        self.assertEqual(len(fake_win.events.shown.handlers), 1)
        self.assertEqual(len(fake_win.events.loaded.handlers), 1)
        with mock.patch.object(ui_launcher, "_apply_native_window_icon") as apply_icon:
            fake_win.events.shown.handlers[0]()
            apply_icon.assert_called_once_with(fake_win)

    def test_ui_favicon_exists_and_is_linked_offline(self):
        favicon = os.path.join(ROOT, "ui", "favicon.png")
        html = read(os.path.join(ROOT, "ui", "index.html"))
        self.assertTrue(os.path.isfile(favicon))
        self.assertIn('<link rel="icon" type="image/png" href="favicon.png">', html)


class TestFrozenPaths(unittest.TestCase):
    def test_ui_launcher_uses_meipass(self):
        src = read(os.path.join(helpers.CODE_DIR, "ui_launcher.py"))
        # ۱.۵۵.۲: مسیر با _find_bundle_dir تشخیص داده می‌شود (PyInstaller + Nuitka + اجرای مستقیم)
        self.assertIn('meipass = getattr(sys, "_MEIPASS", None)', src)
        self.assertIn("def _find_bundle_dir():", src)
        self.assertIn('UI_DIR = os.path.abspath(os.path.join(_BUNDLE, "ui"))', src)

    def test_config_bundle_dir_falls_back_to_the_repo(self):
        import config
        self.assertTrue(config.BUNDLE_DIR)
        self.assertTrue(os.path.isdir(os.path.join(config.BUNDLE_DIR, "Code")))

    def test_git_ignores_build_output(self):
        ignore = read(os.path.join(helpers.REPO_ROOT, os.pardir, ".gitignore"))
        self.assertIn("Printer/build/", ignore)
        self.assertIn("Printer/dist/", ignore)


class TestBundledFontsForExe(unittest.TestCase):
    def test_frozen_font_directory_is_inside_meipass(self):
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as bundle:
            script = ('import sys; sys._MEIPASS=sys.argv[1]; sys.path.insert(0,sys.argv[2]); '
                      'import fonts; print(fonts.FONT_DIR)')
            output = subprocess.check_output([sys.executable, '-c', script, bundle, helpers.CODE_DIR], text=True).strip()
            self.assertEqual(os.path.normpath(output), os.path.join(bundle, 'Assets', 'fonts'))

    def test_webview_launcher_registers_fonts_for_printing_and_cleans_up(self):
        from unittest import mock
        import ui_launcher
        fonts = ui_launcher.fonts
        webview = mock.Mock()
        with mock.patch.dict(sys.modules, {'webview': webview}), \
             mock.patch.object(ui_launcher, 'INDEX_PATH', __file__), \
             mock.patch.object(ui_launcher, 'create_api'), \
             mock.patch.object(ui_launcher, 'build_window'), \
             mock.patch.object(fonts, 'register_fonts') as register, \
             mock.patch.object(fonts, 'unregister_fonts') as unregister:
            self.assertEqual(ui_launcher.main([]), 0)
            register.assert_called_once_with()
            unregister.assert_called_once_with()
            webview.start.assert_called_once()

    def test_all_three_font_files_and_license_are_in_bundled_assets(self):
        for filename in ('Vazirmatn-Regular.ttf', 'Vazirmatn-Medium.ttf', 'Vazirmatn-Bold.ttf', 'OFL.txt'):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, 'Assets', 'fonts', filename)))
        self.assertIn('(ASSETS, "Assets")', read(SPEC))


if __name__ == "__main__":
    unittest.main(verbosity=2)
