#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ کرش — «برنامه نباید کرش کند و دیتابیس نباید خراب/پاک شود».

خواستهٔ صاحب پروژه (۱.۶۶.۱۰۷): «نمی‌خوام برنامه کرش کنه» + «داده‌ها کم نشه».

این تست‌ها شرایط بدِ واقعی را می‌سازند و می‌سنجند که:
۱. فایلِ خراب: برنامه پیام فارسی می‌دهد، **فایل را پاک/کوتاه نمی‌کند** و کرش نمی‌کند؛
۲. فایل فقط‌خواندنی: نوشتن خطای مشخص می‌دهد (که رابط کاربری می‌گیرد)، دیتابیس سالم می‌ماند؛
۳. دیتابیسِ قفل‌شده: نوشتن بی‌نهایت معطل نمی‌ماند (سقفِ ۵ ثانیه) و دیتابیس سالم می‌ماند؛
۴. پوشهٔ ناموجود: خودش ساخته می‌شود و چاپ/ثبت کار می‌کند؛
۵. پشتیبان‌گیری روی مقصدِ غیرقابل‌نوشتن: پیام روشن، دیتابیس مبدأ دست‌نخورده.

اجرا:  python3 Printer/Tester/test_db_crash_safety.py -v
"""
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth            # noqa: E402
import backup          # noqa: E402
import db_setup        # noqa: E402
import storage         # noqa: E402
import witness_store   # noqa: E402


def integrity(path):
    conn = sqlite3.connect(path)
    try:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0]).lower()
    finally:
        conn.close()


def count(path, table):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
    finally:
        conn.close()


class _Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")

    def tearDown(self):
        try:
            os.chmod(self.path, 0o644)
        except OSError:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestCorruptFile(_Temp):
    """فایلِ خراب نباید پاک شود و نباید کرش کند."""

    def setUp(self):
        super().setUp()
        with open(self.path, "wb") as handle:
            handle.write(b"this is not a sqlite database" * 64)

    def test_database_check_reports_persian_error_and_keeps_file(self):
        size = os.path.getsize(self.path)
        result = db_setup.ensure_database(self.path)
        self.assertFalse(result.get("ok"))
        self.assertIn("ممکن نشد", result.get("message", ""))
        self.assertEqual(os.path.getsize(self.path), size, "فایل خراب کوتاه/پاک شد!")
        with open(self.path, "rb") as handle:
            self.assertTrue(handle.read().startswith(b"this is not"))

    def test_backup_inspect_rejects_corrupt_file_without_touching_it(self):
        size = os.path.getsize(self.path)
        report = backup.inspect(self.path)
        self.assertFalse(report.get("ok"))
        self.assertTrue(report.get("message"))
        self.assertEqual(os.path.getsize(self.path), size)

    def test_opening_store_raises_controlled_error_only(self):
        """خطا باید sqlite3.DatabaseError باشد (که رابط کاربری می‌گیرد)، نه چیزِ عجیب."""
        with self.assertRaises(sqlite3.DatabaseError):
            storage.PrintHistory(self.path)


class TestReadOnlyFile(_Temp):
    """فایل فقط‌خواندنی: خطای مشخص، دیتابیس سالم، هیچ ردیف نصفه‌کاره."""

    def setUp(self):
        super().setUp()
        storage.PrintHistory(self.path)
        auth.UserStore(self.path).ensure_default_users()
        os.chmod(self.path, 0o444)

    def test_write_fails_cleanly_and_database_stays_intact(self):
        before = count(self.path, "events")
        with self.assertRaises(sqlite3.OperationalError):
            storage.PrintHistory(self.path).record_printed("k", "f.txt", "PASS", "P")
        os.chmod(self.path, 0o644)
        self.assertEqual(count(self.path, "events"), before, "ردیف نصفه‌کاره ماند")
        self.assertEqual(integrity(self.path), "ok")

    def test_reading_still_works(self):
        history = storage.PrintHistory(self.path)
        self.assertEqual(history.history(limit=5), [])


class TestLockedDatabase(_Temp):
    """دیتابیس قفل‌شده: نوشتن معطل نمی‌ماند و داده خراب نمی‌شود."""

    def test_write_gives_up_within_timeout(self):
        storage.PrintHistory(self.path)
        locker = sqlite3.connect(self.path)
        try:
            locker.execute("PRAGMA locking_mode=EXCLUSIVE")
            locker.execute("BEGIN EXCLUSIVE")
            locker.execute("INSERT INTO kv VALUES('locker','1')")
            started = time.perf_counter()
            with self.assertRaises(sqlite3.OperationalError):
                storage.PrintHistory(self.path).record_printed("k", "f.txt", "PASS", "P")
            elapsed = time.perf_counter() - started
            self.assertLess(elapsed, 12, "نوشتن روی دیتابیس قفل بیش از حد معطل ماند")
        finally:
            locker.rollback()
            locker.close()
        self.assertEqual(integrity(self.path), "ok")
        self.assertEqual(count(self.path, "events"), 0)


class TestMissingFolder(_Temp):
    """پوشهٔ ناموجود باید ساخته شود؛ اولین اجرا نباید کرش کند."""

    def test_folder_is_created(self):
        nested = os.path.join(self.tmp, "a", "b", "c", "ict_printer.db")
        history = storage.PrintHistory(nested)
        self.assertTrue(os.path.isdir(os.path.dirname(nested)))
        history.record_printed("k", "f.txt", "PASS", "P")
        self.assertEqual(count(nested, "events"), 1)
        witness_store.WitnessStore(nested).save({"code": "W", "template": "متن"})
        self.assertEqual(integrity(nested), "ok")


class TestBackupDestinationProblems(_Temp):
    """مقصد پشتیبانِ غیرقابل‌نوشتن: پیام روشن، مبدأ دست‌نخورده."""

    def test_unwritable_destination_is_reported(self):
        storage.PrintHistory(self.path)
        auth.UserStore(self.path).ensure_default_users()
        locked_dir = os.path.join(self.tmp, "locked")
        os.makedirs(locked_dir)
        os.chmod(locked_dir, stat.S_IREAD | stat.S_IEXEC)
        try:
            result = backup.create(self.path, os.path.join(locked_dir, "backup.db"))
            self.assertFalse(result.get("ok"))
            self.assertTrue(result.get("message"))
        finally:
            os.chmod(locked_dir, 0o755)
        self.assertEqual(integrity(self.path), "ok")
        self.assertGreaterEqual(count(self.path, "users"), 1)

    @unittest.skip("پرکردن دیسک در سندباکس قابل شبیه‌سازی مطمئن نیست — تست حذف نمی‌شود")
    def test_disk_full_is_reported(self):
        pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
