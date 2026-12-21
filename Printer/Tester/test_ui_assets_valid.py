# -*- coding: utf-8 -*-
"""سالم‌بودن فایل‌های رابط (HTML/CSS/JS) — نسخهٔ ۱.۶۶.۹۰.

خواستهٔ صاحب پروژه: «برای تست‌هات هرچی که نیاز هست رو نصب کن که بتونی تست‌هاتو
کامل‌تر بگیری».

این تست با ابزارهای واقعی (نه grep) سنجیده می‌شود:
- ``tinycss2``: نگارش CSS؛ هر خطای نگارشی یعنی چیدمان می‌تواند بشکند.
- ``html5lib``: ساختار HTML؛ تگِ بسته‌نشده/تودرتوی غلط.
- ``node --check``: نگارش جاوااسکریپت.
- تطبیق شناسه‌ها: هر ``$('id')`` در ``app.js`` باید در ``index.html`` باشد
  (تست‌های چیدمان و DOM به همین شناسه‌ها وابسته‌اند).
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


class TestCssIsValid(unittest.TestCase):
    def setUp(self):
        try:
            import tinycss2
        except ImportError:                      # pragma: no cover
            self.skipTest("tinycss2 نصب نیست: pip install tinycss2")
        self.tinycss2 = tinycss2
        self.css = read_ui("style.css")

    def test_no_syntax_errors(self):
        rules = self.tinycss2.parse_stylesheet(self.css, skip_comments=True,
                                               skip_whitespace=True)
        errors = [rule for rule in rules if rule.type == "error"]
        self.assertEqual(errors, [], "خطای نگارشی CSS: %r" % errors[:3])
        self.assertGreater(len(rules), 300, "قاعده‌های CSS از دست نرفته باشند")

    def test_every_variable_is_defined_or_has_a_fallback(self):
        defined = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", self.css))
        missing = set()
        for match in re.finditer(r"var\((--[a-zA-Z0-9-]+)\s*(,)?", self.css):
            if match.group(1) not in defined and not match.group(2):
                missing.add(match.group(1))
        self.assertEqual(missing, set(), "متغیرهای تعریف‌نشده: %s" % sorted(missing))

    def test_no_unbalanced_braces(self):
        stripped = re.sub(r"/\*.*?\*/", "", self.css, flags=re.S)
        self.assertEqual(stripped.count("{"), stripped.count("}"))


class TestHtmlIsValid(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")
        self.js = read_ui("app.js")

    def test_html_parses_without_errors(self):
        try:
            import html5lib
        except ImportError:                      # pragma: no cover
            self.skipTest("html5lib نصب نیست: pip install html5lib")
        parser = html5lib.HTMLParser(strict=False)
        parser.parse(self.html)
        self.assertEqual(parser.errors, [], "خطای ساختاری HTML: %r" % parser.errors[:3])

    def test_ids_are_unique(self):
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        repeated = {value for value in ids if ids.count(value) > 1}
        self.assertEqual(repeated, set(), "شناسهٔ تکراری: %s" % sorted(repeated))

    def test_every_id_the_script_uses_exists(self):
        ids = set(re.findall(r'\bid="([^"]+)"', self.html))
        used = set(re.findall(r"\$\('([^']+)'\)", self.js))
        missing = sorted(used - ids)
        self.assertEqual(missing, [], "این شناسه‌ها در HTML نیستند: %s" % missing)
        self.assertGreater(len(used), 200, "همهٔ ارجاع‌های جاوااسکریپت پیدا شوند")


class TestJavaScriptParses(unittest.TestCase):
    def test_app_js_syntax(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node در این محیط نیست")
        result = subprocess.run([node, "--check", os.path.join(UI_DIR, "app.js")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class TestTooling(unittest.TestCase):
    """ابزارهای تست باید در همان مخزن ثبت شده باشند تا هر کسی بتواند اجرا کند."""

    def test_node_test_tooling_is_recorded(self):
        folder = os.path.join(HERE, "ui_tests")
        self.assertTrue(os.path.isfile(os.path.join(folder, "package.json")))
        self.assertTrue(os.path.isfile(os.path.join(folder, "run_dom_tests.js")))
        with io.open(os.path.join(folder, "package.json"), encoding="utf-8") as handle:
            data = handle.read()
        self.assertIn("jsdom", data, "ابزار DOM باید در package.json ثبت باشد")

    def test_node_modules_is_not_committed(self):
        root = os.path.abspath(os.path.join(HERE, "..", ".."))
        ignore = os.path.join(root, ".gitignore")
        with io.open(ignore, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("node_modules", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
