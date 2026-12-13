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
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

RUNTIME_DIRS = [
    os.path.join("Code"),
    os.path.join("Code", "database_modules"),
    os.path.join("Printer", "Code"),
]


def _py_files():
    for d in RUNTIME_DIRS:
        full = os.path.join(REPO_ROOT, d)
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
        with open(os.path.join(REPO_ROOT, "Code", "app.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("logging", src)
        self.assertIn("FileHandler", src)

    def test_no_raw_error_string_to_client(self):
        # A10: پیام خطای خام نباید به کلاینت برگردد
        for rel in (os.path.join("Code", "app.py"),
                    os.path.join("Code", "api_routes.py")):
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
                src = fh.read().replace('"', "'")
            self.assertNotIn("jsonify({'error': str(e)})", src, rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
