# -*- coding: utf-8 -*-
"""
تست ضدابولگری compare.js (رفع XSS — یافته B2)
اجرا: python -m unittest Tester.test_compare_xss -v

دو بررسی:
1. رفتاری: تابع escapeHtml از خود فایل compare.js استخراج و با node اجرا می‌شود
   و کاراکترهای خطرناک را خنثی می‌کند.
2. ایستا: هیچ متنِ آمده از فایل پترن دیگر بدون escape داخل innerHTML قرار نمی‌گیرد.
"""
import os
import re
import shutil
import subprocess
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
COMPARE_JS = os.path.join(REPO_ROOT, "Code", "static", "JS", "compare.js")


def read_compare_js():
    with open(COMPARE_JS, encoding="utf-8", errors="ignore") as f:
        return f.read()


class TestStaticEscaping(unittest.TestCase):
    def setUp(self):
        self.content = read_compare_js()

    def test_escape_function_defined(self):
        self.assertRegex(self.content, r"function escapeHtml\s*\(")

    def test_attribute_value_escaped(self):
        self.assertNotIn('value="${header}"', self.content)
        self.assertIn("value=\"${escapeHtml(header)}\"", self.content)

    def test_header_span_escaped(self):
        self.assertNotIn("<span>${header}</span>", self.content)
        self.assertIn("<span>${escapeHtml(header)}</span>", self.content)

    def test_table_header_escaped(self):
        self.assertNotIn("<th>${col}</th>", self.content)
        self.assertIn("<th>${escapeHtml(col)}</th>", self.content)

    def test_cell_value_escaped(self):
        self.assertNotIn('<td class="${cellClass}">${cellValue}</td>', self.content)
        self.assertIn('<td class="${cellClass}">${escapeHtml(cellValue)}</td>', self.content)

    def test_error_message_escaped(self):
        self.assertNotIn("${result.error}", self.content)
        self.assertIn("${escapeHtml(result.error)}", self.content)


@unittest.skipUnless(shutil.which("node"), "node در دسترس نیست — تست رفتاری escapeHtml رد شد")
class TestEscapeHtmlBehavior(unittest.TestCase):
    def test_escape_html_with_node(self):
        content = read_compare_js()
        match = re.search(r"function escapeHtml\([^)]*\)\s*\{.*?\n\}", content, re.DOTALL)
        self.assertIsNotNone(match, "تابع escapeHtml در compare.js پیدا نشد")
        script = match.group(0) + """
        const cases = [
            ['<img src=x onerror=alert(1)>', '&lt;img src=x onerror=alert(1)&gt;'],
            ['a & b', 'a &amp; b'],
            ['"><script>', '&quot;&gt;&lt;script&gt;'],
            ['plain', 'plain'],
            [123, '123'],
        ];
        for (const [input, expected] of cases) {
            const got = escapeHtml(input);
            if (got !== expected) {
                console.error('FAIL', JSON.stringify(input), '->', JSON.stringify(got), 'expected', JSON.stringify(expected));
                process.exit(1);
            }
        }
        console.log('escapeHtml OK');
        """
        result = subprocess.run(["node", "-e", script],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, f"رفتار escapeHtml اشتباه است: {result.stderr}")
        self.assertIn("escapeHtml OK", result.stdout)


class TestCompareTemplateStillValid(unittest.TestCase):
    def test_node_syntax_check(self):
        if not shutil.which("node"):
            self.skipTest("node در دسترس نیست")
        result = subprocess.run(["node", "--check", COMPARE_JS],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, f"compare.js خطای سینتکس دارد: {result.stderr}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
