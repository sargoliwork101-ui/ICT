#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تسترِ ابزار «بررسیِ بی‌خطرِ دیتابیس» (`Printer/Tester/check_my_db.py`).

قانون پروژه: هر ابزاری که به دادهٔ کاربر دست می‌زند، خودش هم تستر دارد.
این تست‌ها ثابت می‌کنند:

۱. روی دیتابیس سالم: خروجی ۰ و پیام «هیچ ردیف و هیچ ستونی کم نشد»؛
۲. روی دیتابیس قدیمی: ردیف‌ها سالم می‌مانند و فقط ستون/جدولِ تازه گزارش می‌شود؛
۳. روی فایل خراب: کرش نمی‌کند، خروجی ۳ و **بایت‌های فایل عوض نمی‌شود**؛
۴. فایل ناموجود: خروجی ۱ و پیام فارسی؛
۵. **فایل اصلی هرگز تغییر نمی‌کند** (هش قبل/بعد یکی است) — حتی وقتی مهاجرت لازم است.

اجرا:  python3 Printer/Tester/test_db_check_tool.py -v
"""
import contextlib
import hashlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth            # noqa: E402
import check_my_db     # noqa: E402
import storage         # noqa: E402


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def run_tool(path):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = check_my_db.report(path)
    return code, buffer.getvalue()


class TestCheckTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _healthy(self):
        path = os.path.join(self.tmp, "healthy.db")
        history = storage.PrintHistory(path)
        users = auth.UserStore(path)
        users.ensure_default_users()
        for index in range(5):
            history.record_printed("k%d" % index, "Board_%d.txt" % index, "PASS", "POSTEK")
        return path

    def _legacy(self):
        import test_db_data_preservation as fixture
        path = os.path.join(self.tmp, "legacy.db")
        fixture.build_legacy_db(path)
        return path

    def test_healthy_database_reports_no_loss(self):
        path = self._healthy()
        before = digest(path)
        code, out = run_tool(path)
        self.assertEqual(code, 0, out)
        self.assertIn("هیچ ردیف و هیچ ستونی کم نشد", out)
        self.assertEqual(digest(path), before, "ابزار به فایل اصلی دست زد!")

    def test_legacy_database_keeps_every_row(self):
        path = self._legacy()
        before = digest(path)
        code, out = run_tool(path)
        self.assertEqual(code, 0, out)
        self.assertIn("هیچ ردیف و هیچ ستونی کم نشد", out)
        self.assertIn("ستون‌های تازه", out)      # ستون‌های تازه گزارش می‌شوند
        self.assertEqual(digest(path), before)

    def test_corrupt_file_is_reported_without_crash(self):
        path = os.path.join(self.tmp, "corrupt.db")
        with open(path, "wb") as handle:
            handle.write(b"not a database" * 20)
        before = digest(path)
        code, out = run_tool(path)
        self.assertEqual(code, 3, out)
        self.assertIn("دیتابیس سالم نیست", out)
        self.assertEqual(digest(path), before, "فایل خراب دست‌کاری شد!")

    def test_missing_file(self):
        code, out = run_tool(os.path.join(self.tmp, "missing.db"))
        self.assertEqual(code, 1, out)
        self.assertIn("وجود ندارد", out)

    def test_healthy_database_reports_no_broken_links(self):
        """۱.۶۶.۱۱۲: ابزار باید صریحاً بگوید هیچ وابستگی‌ای نشکسته است."""
        path = self._healthy()
        code, out = run_tool(path)
        self.assertEqual(code, 0, out)
        self.assertIn("وابستگی‌ها: ✅", out)

    def test_dangling_user_link_is_caught(self):
        """اگر ردیفی به کاربرِ ناموجود اشاره کند، ابزار باید قرمز شود.

        این همان خواستهٔ «وابستگی‌ها نباید از بین بره» است: خرابی حدس زده
        نمی‌شود، شمرده می‌شود.
        """
        path = self._healthy()
        history = storage.PrintHistory(path)
        history.record_event("orphan1", "f.txt", "PASS", "printed", user="admin")
        conn = sqlite3.connect(path)
        try:
            conn.execute("UPDATE events SET user_id = 9999 WHERE unique_id='orphan1'")
            conn.commit()
        finally:
            conn.close()
        code, out = run_tool(path)
        self.assertEqual(code, 2, out)
        self.assertIn("کاربرِ ناموجود", out)

    def test_report_lists_tables_and_counts(self):
        path = self._healthy()
        code, out = run_tool(path)
        self.assertEqual(code, 0)
        self.assertIn("printed_ids", out)
        self.assertIn("users", out)
        self.assertIn("integrity_check", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
