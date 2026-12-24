# -*- coding: utf-8 -*-
"""
بهداشت کد (بازبینی ۲۰۲۶-۱۲-۱۳):
- `except:` برهنه در کد اجرایی ممنوع است (قانون ۱۱).
- کد اجرایی باید به‌جای print خام، logging داشته باشد (A13/A14).
- پیام خطای خام نباید به کلاینت برگردد (A10).
اجرا: python -m unittest Tester.test_code_hygiene -v
"""
import os
import re
import subprocess
import sys
import unittest

try:
    import pyflakes  # noqa: F401
    _HAS_PYFLAKES = True
except ImportError:
    _HAS_PYFLAKES = False

# ۱.۶۶.۱۳۰: کد آنالایزر به پوشهٔ «آنالایزر» منتقل شد. REPO_ROOT همان پوشهٔ
# آنالایزر است و پوشهٔ برنامهٔ چاپ (Printer) یک سطح بالاتر است.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WORKSPACE_ROOT = os.path.abspath(os.path.join(REPO_ROOT, ".."))

RUNTIME_DIRS = [
    os.path.join("Code"),
    os.path.join("Code", "api_routes"),   # پکیج شده در ماژولارسازی ۲۰۲۶-۱۲-۱۳
    os.path.join("Code", "database_modules"),
]


def _py_files():
    for full in [os.path.join(REPO_ROOT, d) for d in RUNTIME_DIRS] \
            + [os.path.join(WORKSPACE_ROOT, "Printer", "Code")]:
        for name in sorted(os.listdir(full)):
            if name.endswith(".py"):
                yield os.path.join(full, name)


class TestNoBareExcept(unittest.TestCase):
    def test_no_bare_except_in_runtime_code(self):
        pattern = re.compile(r"^\s*except\s*:")
        offenders = []
        for path in _py_files():
            with open(path, encoding="utf-8", errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    if pattern.match(line):
                        offenders.append(f"{os.path.relpath(path, REPO_ROOT)}:{lineno}")
        self.assertEqual(offenders, [],
                         f"except برهنه پیدا شد: {', '.join(offenders)}")


class TestLoggingConfigured(unittest.TestCase):
    def test_app_configures_file_logging(self):
        # ماژولارسازی ۲۰۲۶-۱۲-۱۳: بلوک لاگ به app_logging.py رفت؛
        # تست هر دو طرف را می‌سنجد (ماژول + سیم‌کشی اپ).
        with open(os.path.join(REPO_ROOT, "Code", "app_logging.py"), encoding="utf-8") as fh:
            mod_src = fh.read()
        self.assertIn("RotatingFileHandler", mod_src)
        with open(os.path.join(REPO_ROOT, "Code", "app.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("from app_logging import setup_logging", src)
        self.assertIn("setup_logging()", src)

    def test_no_raw_error_string_to_client(self):
        # A10: پیام خطای خام نباید به کلاینت برگردد
        client_files = [os.path.join("Code", "app.py"),
                        os.path.join("Code", "system_routes.py")]
        pkg_dir = os.path.join(REPO_ROOT, "Code", "api_routes")
        client_files += [os.path.join("Code", "api_routes", n)
                         for n in sorted(os.listdir(pkg_dir)) if n.endswith(".py")]
        for rel in client_files:
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
                src = fh.read().replace('"', "'")
            self.assertNotIn("jsonify({'error': str(e)})", src, rel)


class TestPyflakesClean(unittest.TestCase):
    """پاک‌سازی کد مرده (۲۰۲۶-۱۲-۱۳): کد ریشه باید بدون هشدار pyflakes باشد.
    فقط `Code/` (ریشه) — پرینتر چند import عمدی probe دارد (webview/clr) که
    مستند و عمداً نگه داشته شده‌اند."""

    @unittest.skipUnless(_HAS_PYFLAKES, "pyflakes نصب نیست")
    def test_root_code_has_no_pyflakes_warnings(self):
        result = subprocess.run(
            [sys.executable, "-m", "pyflakes",
             os.path.join("Code"), os.path.join("Code", "database_modules")],
            capture_output=True, text=True, cwd=REPO_ROOT, timeout=60)
        output = (result.stdout + result.stderr).strip()
        self.assertEqual(output, "",
                         "هشدار pyflakes در کد ریشه:\n" + output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
