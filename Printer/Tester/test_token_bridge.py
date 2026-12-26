# -*- coding: utf-8 -*-
# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «ورود ادمین با کد ۴ رقمیِ گوشی» (۱.۶۶.۱۳۴)
# -------------------------------------------------------------------
"""قراردادهایی که این تست قفل می‌کند:

۱) **پیش‌فرض خاموش**: تا وقتی صاحب پروژه در تنظیمات روشنش نکند، ورود با کد
   گوشی هیچ تغییری در برنامه نمی‌دهد (خطر «یکو کل برنامه از کار بیفتد»).
۲) الگوریتم دقیقاً همان `TokenGenerator/reference/token_reference.py` است
   (بردارهای ثابت) تا کدِ گوشی و کدِ کامپیوتر همیشه یکی باشد.
۳) کد ۶۰ ثانیه، یک‌بارمصرف (چالش تازه هر بار)، و بعد از ۳ خطا ۶۰ ثانیه قفل.
۴) کلید از فایل متنی `admin_key.txt` خوانده می‌شود و نبودنش هیچ‌چیز را نمی‌شکند.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE not in sys.path:
    sys.path.insert(0, CODE)

import storage            # noqa: E402
import token_bridge       # noqa: E402

KEY = "ICT-fBXk5OqApRH0EI06dYJ0g799QEg4"


def read(path):
    """خواندن فایل متنی (با بستنِ درست تا ResourceWarning ندهد)."""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class FakeHistory:
    """همان چیزی که token_bridge لازم دارد: get_kv/set_kv (بدون دیتابیس)."""

    def __init__(self, data=None):
        self.data = dict(data or {})

    def get_kv(self, key, default=""):
        return self.data.get(key, default)

    def set_kv(self, key, value):
        self.data[key] = str(value)


class AlgorithmTest(unittest.TestCase):
    """بردارها از TokenGenerator/reference/token_reference.py گرفته شده‌اند."""

    def test_vectors_match_the_phone_app(self):
        vectors = {"0000": "6845", "1234": "4309", "9999": "9021",
                   "4802": "1852", "0001": "1786"}
        for challenge, expected in vectors.items():
            with self.subTest(challenge=challenge):
                self.assertEqual(expected, token_bridge.response_for_challenge(KEY, challenge))

    def test_more_vectors(self):
        self.assertEqual("0103", token_bridge.response_for_challenge("simplekey", "1234"))
        self.assertEqual("8744", token_bridge.response_for_challenge("کلید فارسی من", "4321"))

    def test_always_four_digits(self):
        for index in range(300):
            challenge = str(index % 10000).zfill(4)
            code = token_bridge.response_for_challenge(KEY, challenge)
            self.assertEqual(4, len(code))
            self.assertTrue(code.isdigit())

    def test_persian_digits_are_accepted(self):
        # کاربر ممکن است با کیبورد فارسی تایپ کند
        self.assertEqual(token_bridge.response_for_challenge(KEY, "1234"),
                         token_bridge.response_for_challenge(KEY, "۱۲۳۴"))

    def test_verify_response(self):
        self.assertTrue(token_bridge.verify_response(KEY, "1234", "4309"))
        self.assertFalse(token_bridge.verify_response(KEY, "1234", "4308"))
        self.assertTrue(token_bridge.verify_response(KEY, "1234", " 4309 "))

    def test_verify_rejects_junk(self):
        self.assertFalse(token_bridge.verify_response("", "1234", "4309"))
        self.assertFalse(token_bridge.verify_response(KEY, "123", "4309"))
        self.assertFalse(token_bridge.verify_response(KEY, "1234", "43"))
        self.assertFalse(token_bridge.verify_response(KEY, "12a4", "4309"))

    def test_challenge_is_four_digits(self):
        for _ in range(50):
            challenge = token_bridge.new_challenge()
            self.assertTrue(token_bridge.is_challenge(challenge), challenge)
            self.assertEqual(4, len(challenge))


class ModeTest(unittest.TestCase):
    def test_default_is_off(self):
        history = FakeHistory()
        self.assertEqual(token_bridge.MODE_OFF, token_bridge.mode(history))
        self.assertFalse(token_bridge.is_enabled(history))
        self.assertFalse(token_bridge.is_token_only(history))

    def test_unknown_value_never_locks_the_app(self):
        history = FakeHistory({"admin_token_mode": "چیز عجیب"})
        self.assertEqual(token_bridge.MODE_OFF, token_bridge.mode(history))
        self.assertFalse(token_bridge.is_enabled(history))

    def test_set_and_read(self):
        history = FakeHistory()
        token_bridge.set_mode(history, token_bridge.MODE_BOTH)
        self.assertTrue(token_bridge.is_enabled(history))
        self.assertFalse(token_bridge.is_token_only(history))
        token_bridge.set_mode(history, token_bridge.MODE_ONLY)
        self.assertTrue(token_bridge.is_enabled(history))
        self.assertTrue(token_bridge.is_token_only(history))
        token_bridge.set_mode(history, token_bridge.MODE_OFF)
        self.assertFalse(token_bridge.is_enabled(history))

    def test_token_only_needs_the_key_to_take_effect(self):
        """۱.۶۶.۱۳۶: بدون کلید، «فقط کد گوشی» ادمین را قفل نمی‌کند."""
        history = FakeHistory({"admin_token_mode": "only"})
        with mock.patch.object(token_bridge, "has_key", return_value=False):
            self.assertFalse(token_bridge.is_token_only(history))
            self.assertFalse(token_bridge.state(history)["token_only"])
        with mock.patch.object(token_bridge, "has_key", return_value=True):
            self.assertTrue(token_bridge.is_token_only(history))

    def test_labels_cover_all_modes(self):
        for mode in token_bridge.MODES:
            self.assertIn(mode, token_bridge.MODE_LABELS)

    def test_state_shape(self):
        state = token_bridge.state(FakeHistory())
        for key in ("mode", "modes", "enabled", "token_only", "key_found",
                    "key_file", "key_hint", "challenge_seconds", "max_fails", "lock_seconds"):
            self.assertIn(key, state)
        self.assertEqual(token_bridge.MODE_OFF, state["mode"])
        self.assertEqual(60, state["challenge_seconds"])
        self.assertEqual(3, state["max_fails"])


class LockTest(unittest.TestCase):
    def test_three_failures_lock_for_a_minute(self):
        history = FakeHistory()
        now = 1_000_000
        self.assertEqual((1, 0), token_bridge.register_failure(history, now))
        self.assertEqual((2, 0), token_bridge.register_failure(history, now))
        count, lock = token_bridge.register_failure(history, now)
        self.assertEqual(3, count)
        self.assertEqual(token_bridge.LOCK_SECONDS, lock)
        self.assertTrue(token_bridge.is_locked(history, now))
        self.assertEqual(60, token_bridge.lock_remaining(history, now))
        self.assertTrue(token_bridge.is_locked(history, now + 59))
        self.assertFalse(token_bridge.is_locked(history, now + 60))

    def test_success_clears_counter(self):
        history = FakeHistory()
        token_bridge.register_failure(history, 1)
        token_bridge.reset_failures(history)
        self.assertEqual(0, token_bridge.fails(history))
        self.assertFalse(token_bridge.is_locked(history, 1))

    def test_counter_survives_reopening(self):
        # شمارنده در دیتابیس است، نه در حافظهٔ پنجره
        directory = tempfile.mkdtemp(prefix="ict_token_")
        try:
            db_path = os.path.join(directory, "t.db")
            history = storage.PrintHistory(db_path)
            token_bridge.register_failure(history, 5)
            again = storage.PrintHistory(db_path)
            self.assertEqual(1, token_bridge.fails(again))
            token_bridge.reset_failures(again)
            self.assertEqual(0, token_bridge.fails(storage.PrintHistory(db_path)))
        finally:
            shutil.rmtree(directory, ignore_errors=True)


class KeyFileTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="ict_key_")

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_read_key_strips_newline(self):
        path = os.path.join(self.directory, token_bridge.KEY_FILE_NAME)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(KEY + "\r\n")
        self.assertEqual(KEY, token_bridge.read_key(path))

    def test_missing_file_is_empty(self):
        self.assertEqual("", token_bridge.read_key(os.path.join(self.directory, "nope.txt")))

    def test_key_candidates_are_absolute(self):
        for path in token_bridge.key_candidates():
            self.assertTrue(os.path.isabs(path), path)
            self.assertTrue(path.endswith(token_bridge.KEY_FILE_NAME))

    def test_hint_is_persian_and_helpful(self):
        hint = token_bridge.key_hint()
        self.assertIn(token_bridge.KEY_FILE_NAME, hint)


class NoBreakTest(unittest.TestCase):
    """قفلِ خواستهٔ صاحب پروژه: «دقت کن برنامه خراب نشه»."""

    def test_settings_bridge_exposes_admin_token(self):
        import settings_bridge
        self.assertTrue(hasattr(settings_bridge, "token_bridge"))
        source = read(os.path.join(CODE, "settings_bridge.py"))
        self.assertIn('"admin_token"', source)
        self.assertIn('admin_token_mode', source)

    def test_login_window_has_token_button(self):
        source = read(os.path.join(CODE, "login.py"))
        self.assertIn("token_bridge", source)
        self.assertIn("ورود با کد گوشی", source)
        # دکمه فقط وقتی ساخته می‌شود که روشن باشد
        self.assertIn("if token_on:", source)
        # رمز ادمین در حالت «فقط کد» بسته است
        self.assertIn("token_only and role == \"admin\"", source)

    def test_admin_username_is_not_remembered_for_token_login(self):
        source = read(os.path.join(CODE, "login.py"))
        start = source.index("def token_success():")
        block = source[start:start + 700]
        self.assertNotIn("remember_username", block)

    def test_tk_settings_window_has_the_option(self):
        source = read(os.path.join(CODE, "printer_app.py"))
        self.assertIn("token_bridge.set_mode", source)
        self.assertIn("var_token_mode", source)
        self.assertIn("MODE_LABELS", source)

    def test_ui_has_the_settings_card(self):
        html = read(os.path.abspath(os.path.join(HERE, "..", "ui", "index.html")))
        self.assertIn('id="set-admin-token-mode"', html)
        self.assertIn('id="admin-token-key"', html)

    def test_ui_setting_has_its_own_tab(self):
        """۱.۶۶.۱۳۷: صاحب پروژه گفت «هیچ جاییش نمی‌شود تنظیم کرد» — تبِ جدا خورد."""
        html = read(os.path.abspath(os.path.join(HERE, "..", "ui", "index.html")))
        self.assertIn('data-sub="security"', html)
        self.assertIn('id="set-security"', html)
        start = html.index('id="set-security"')
        end = html.index('id="set-print"')
        block = html[start:end]
        self.assertIn('id="set-admin-token-mode"', block, "کنترل داخل تبِ خودش است")
        js = read(os.path.abspath(os.path.join(HERE, "..", "ui", "app.js")))
        self.assertIn("'security'", js, "showSub باید تب تازه را بشناسد")
        js = read(os.path.abspath(os.path.join(HERE, "..", "ui", "app.js")))
        self.assertIn("admin_token_mode", js)
        self.assertIn("adminToken.key_hint", js)


class PhonePreviewTest(unittest.TestCase):
    """پیش‌نمایشِ وبِ اپ گوشی (`TokenGenerator/preview/index.html`) — فقط دیدن."""

    def setUp(self):
        self.path = os.path.abspath(os.path.join(
            HERE, "..", "..", "TokenGenerator", "preview", "index.html"))
        with open(self.path, encoding="utf-8") as handle:
            self.html = handle.read()

    def test_preview_exists_and_is_not_part_of_the_apk(self):
        self.assertTrue(os.path.isfile(self.path))
        self.assertNotIn(os.sep + "src" + os.sep, self.path)
        self.assertIn("<!doctype html>", self.html.lower())

    def test_preview_has_both_tabs_and_the_dark_palette(self):
        for text in ("کد ورود", "کلید", "جنراتور کد ادمین", "ساختن کد ورود"):
            self.assertIn(text, self.html, text)
        for color in ("#0b1120", "#0f172a", "#00f2ff", "#00ff99"):
            self.assertIn(color, self.html, color)

    def test_preview_uses_the_real_algorithm_and_bundled_key(self):
        self.assertIn('CHALLENGE_PREFIX = "ADMIN|"', self.html)
        self.assertIn("% 10000n", self.html)
        self.assertIn("HMAC", self.html)
        self.assertIn("androidApp/Key/admin_key.txt", self.html)
        # هیچ کپیِ دومی از متن کلید داخل فایل نیست
        self.assertNotIn("ICT-fBXk5OqApRH0EI06dYJ0g799QEg4", self.html)


class PhoneUpdateTest(unittest.TestCase):
    """۱.۳.۰: «به‌روزرسانی از داخلِ خودِ اپ» — سیم‌کشیِ اندروید و گیت‌هاب."""

    ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

    def read(self, *parts):
        with open(os.path.join(self.ROOT, *parts), encoding="utf-8") as handle:
            return handle.read()

    def test_shared_logic_and_its_tests_exist(self):
        logic = self.read("TokenGenerator", "core", "src", "commonMain", "kotlin",
                          "ir", "ict", "token", "AppUpdate.kt")
        for needle in ("releases/latest", "sargoliwork101-ui/ICT", "fun isNewer",
                       "fun compareVersions", "fun pickApkAsset"):
            self.assertIn(needle, logic, needle)
        tests = self.read("TokenGenerator", "core", "src", "commonTest", "kotlin",
                          "ir", "ict", "token", "AppUpdateTest.kt")
        self.assertIn("class AppUpdateTest", tests)
        self.assertIn("1.10", tests, "مقایسهٔ عددی باید تست داشته باشد")

    def test_android_manifest_grants_only_what_the_updater_needs(self):
        manifest = self.read("TokenGenerator", "androidApp", "src", "main",
                             "AndroidManifest.xml")
        self.assertIn("android.permission.INTERNET", manifest)
        self.assertIn("android.permission.REQUEST_INSTALL_PACKAGES", manifest)
        self.assertIn("androidx.core.content.FileProvider", manifest)
        self.assertIn("${applicationId}.fileprovider", manifest)
        paths = self.read("TokenGenerator", "androidApp", "src", "main", "res",
                          "xml", "file_paths.xml")
        self.assertIn('path="updates/"', paths)

    def test_app_wires_the_update_card(self):
        activity = self.read("TokenGenerator", "androidApp", "src", "main", "kotlin",
                             "ir", "ict", "token", "app", "MainActivity.kt")
        for needle in ("AppUpdate.LATEST_RELEASE_URL", "buildUpdateCard()",
                       "«بررسی به‌روزرسانی»".strip("«»"), "downloadAndInstall",
                       "FileProvider.getUriForFile", "ACTION_MANAGE_UNKNOWN_APP_SOURCES"):
            self.assertIn(needle, activity, needle)
        gradle = self.read("TokenGenerator", "androidApp", "build.gradle.kts")
        self.assertIn('versionName = "1.4.1"', gradle)
        self.assertIn('versionCode = 6', gradle)

    def test_workflow_publishes_a_release_with_the_apk(self):
        workflow = self.read(".github", "workflows", "token-apk.yml")
        self.assertIn("publish_version", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("gh release upload", workflow)
        self.assertIn("contents: write", workflow)
        top_level = workflow.split("jobs:")[0]
        self.assertNotIn("contents: write", top_level,
                         "دسترسی نوشتن نباید سراسری باشد")


class PhoneIconTest(unittest.TestCase):
    """۱.۴.۰: آیکونِ تازهٔ اپ — طرحِ «کارتِ کدِ ۴ خانه‌ای» به‌جای حلقهٔ قبلی."""

    ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

    def test_builder_holds_the_new_design(self):
        with open(os.path.join(self.ROOT, "TokenGenerator", "tools",
                               "build_icons.py"), encoding="utf-8") as handle:
            source = handle.read()
        for needle in ("BG_TOP = (11, 17, 32)", "CYAN = (0, 242, 255)",
                       "GREEN = (0, 255, 153)", "GaussianBlur", "_preview()"):
            self.assertIn(needle, source, needle)
        self.assertNotIn('draw.ellipse((inset, inset', source,
                         "حلقهٔ طرحِ قبلی نباید برگردد")

    def test_every_density_icon_exists_with_the_right_size(self):
        from PIL import Image
        sizes = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
        for density, size in sizes.items():
            folder = os.path.join(self.ROOT, "TokenGenerator", "androidApp", "src",
                                  "main", "res", "mipmap-" + density)
            for name in ("ic_launcher.png", "ic_launcher_round.png"):
                path = os.path.join(folder, name)
                self.assertTrue(os.path.isfile(path), path)
                with Image.open(path) as image:
                    self.assertEqual((size, size), image.size, path)
        preview = os.path.join(self.ROOT, "TokenGenerator", "Icon-Preview.png")
        self.assertTrue(os.path.isfile(preview))

    def test_adaptive_icon_uses_the_app_background_colour(self):
        values = os.path.join(self.ROOT, "TokenGenerator", "androidApp", "src",
                              "main", "res", "values", "colors.xml")
        with open(values, encoding="utf-8") as handle:
            colors = handle.read()
        self.assertIn("#0B1120", colors)
        anydpi = os.path.join(self.ROOT, "TokenGenerator", "androidApp", "src",
                              "main", "res", "mipmap-anydpi-v26", "ic_launcher.xml")
        with open(anydpi, encoding="utf-8") as handle:
            xml = handle.read()
        self.assertIn("@color/icon_background", xml)
        self.assertIn("@mipmap/ic_launcher_foreground", xml)


class SecretKeyTest(unittest.TestCase):
    """۱.۴.۱: کلید ادمین در مخزنِ عمومی نمی‌ماند — Secret + فایلِ محلی."""

    ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

    def test_key_files_are_not_tracked(self):
        try:
            out = subprocess.run(["git", "ls-files"], cwd=self.ROOT, check=True,
                                 capture_output=True, text=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git در دسترس نیست")
        tracked = [line for line in out.splitlines() if "admin_key" in line]
        self.assertEqual([], [line for line in tracked if not line.endswith(".example.txt")],
                         "فایلِ کلید نباید کامیت شود")

    def test_gitignore_covers_both_key_paths(self):
        with open(os.path.join(self.ROOT, ".gitignore"), encoding="utf-8") as handle:
            ignore = handle.read()
        self.assertIn("Printer/admin_key.txt", ignore)
        self.assertIn("TokenGenerator/androidApp/Key/admin_key.txt", ignore)

    def test_workflow_builds_the_key_from_the_secret(self):
        with open(os.path.join(self.ROOT, ".github", "workflows", "token-apk.yml"),
                  encoding="utf-8") as handle:
            workflow = handle.read()
        self.assertIn("secrets.ADMIN_KEY", workflow)
        self.assertIn("assets/admin_key.txt", workflow)
        self.assertIn("::warning::Secret ADMIN_KEY", workflow,
                      "نبودِ Secret باید هشدار بدهد نه سکوت")
        self.assertNotIn("fBXk5OqApRH0EI06", workflow)

    def test_example_files_exist(self):
        for path in (("Printer", "admin_key.example.txt"),
                     ("TokenGenerator", "androidApp", "Key", "admin_key.example.txt")):
            full = os.path.join(self.ROOT, *path)
            self.assertTrue(os.path.isfile(full), full)
            with open(full, encoding="utf-8") as handle:
                text = handle.read().strip()
            self.assertTrue(text.startswith("ICT-"), text)
            self.assertNotIn("fBXk5OqApRH0EI06", text, "کلیدِ بازنشسته نباید نمونه باشد")


if __name__ == "__main__":
    unittest.main()
