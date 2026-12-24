#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تسترِ «فشرده‌کردنِ جدولِ کلیدهای ضدتکرار» — مرحلهٔ ۴ نقشهٔ دیتابیس (۱.۶۶.۱۱۳).

خواستهٔ صاحب پروژه: «حجم داده‌ها را بتونیم کنترل کنیم» **بدون** اینکه «هیچ داده‌ای
حذف شود» یا «قابلیتی از بین برود».

کاری که کد می‌کند: جدولِ `printed_ids` (کلیدِ اصلی‌اش متن است) به حالت
`WITHOUT ROWID` تبدیل می‌شود. در حالتِ معمولی هر ردیف دو بار روی دیسک است
(یک‌بار در جدول، یک‌بار در ایندکسِ خودکارِ کلید)؛ در حالتِ بدون‌ردیف یک بار.
**هیچ ستون و هیچ ردیفی حذف نمی‌شود.**

اجرا:  python3 Printer/Tester/test_db_printed_keys_pack.py -v
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import dedup     # noqa: E402
import storage   # noqa: E402

COLUMNS = ("unique_id", "printed_at", "printer", "status", "filename")


def query(path, sql, params=()):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def table_sql(path, name):
    found = query(path, "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,))
    return (found[0]["sql"] or "") if found else ""


def build_legacy(path, keys=200):
    """دیتابیس قدیمی: printed_ids معمولی (با ردیفِ پنهان) و چند کلید."""
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE printed_ids(unique_id TEXT PRIMARY KEY, "
                     "printed_at TEXT NOT NULL, printer TEXT, status TEXT, filename TEXT)")
        # کلیدها با پیشوندِ تازه ساخته می‌شوند تا مهاجرتِ «کلیدهای ترکیبیِ قدیمی»
        # آن‌ها را نشکند (آن مهاجرت تستِ جداگانه دارد) و تعداد قابل‌مقایسه بماند.
        conn.executemany("INSERT INTO printed_ids VALUES(?,?,?,?,?)",
                         [(dedup.KEY_PREFIX + "serial:SN-%04d" % i, "2026-01-05T08:00:00",
                           "POSTEK", "PASS", "Board_%d.txt" % i) for i in range(keys)])
        conn.commit()
    finally:
        conn.close()


class PackBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestPackingKeepsEveryKey(PackBase):
    def test_legacy_table_is_converted_with_every_key_and_value(self):
        build_legacy(self.path, keys=300)
        before = query(self.path, "SELECT * FROM printed_ids ORDER BY unique_id")
        report = storage.PrintHistory(self.path).packed_keys
        self.assertEqual(report["status"], "packed", report)
        self.assertIn("WITHOUT ROWID", table_sql(self.path, "printed_ids").upper(),
                      "جدول به حالتِ بدون‌ردیف تبدیل نشد")
        after = query(self.path, "SELECT * FROM printed_ids ORDER BY unique_id")
        self.assertEqual(len(before), len(after), "تعداد کلیدها عوض شد")
        self.assertEqual(before, after, "مقدارِ کلیدها بعد از تبدیل عوض شد")

    def test_no_column_is_dropped(self):
        build_legacy(self.path, keys=20)
        storage.PrintHistory(self.path)
        columns = [row["name"] for row in query(self.path, "PRAGMA table_info(printed_ids)")]
        self.assertEqual(columns, list(COLUMNS), "ستون‌ها کم یا زیاد شدند")

    def test_fresh_database_is_packed_from_the_start(self):
        storage.PrintHistory(self.path)
        self.assertIn("WITHOUT ROWID", table_sql(self.path, "printed_ids").upper())
        self.assertEqual(query(self.path, "SELECT name FROM sqlite_master "
                                          "WHERE type='table' AND name='printed_ids_old'"), [])

    def test_old_copy_is_freed_only_after_verification(self):
        build_legacy(self.path, keys=50)
        storage.PrintHistory(self.path)
        kept = query(self.path, "SELECT name FROM sqlite_master "
                                "WHERE type='table' AND name='printed_ids_old'")
        self.assertEqual(len(kept), 1, "نسخهٔ قبلی نگه داشته نشد")
        storage.PrintHistory(self.path)        # اجرای دوم: مقایسه و آزادسازی
        gone = query(self.path, "SELECT name FROM sqlite_master "
                                "WHERE type='table' AND name='printed_ids_old'")
        self.assertEqual(gone, [], "نسخهٔ تکراری بعد از تأیید آزاد نشد")
        self.assertEqual(len(query(self.path, "SELECT * FROM printed_ids")), 50)

    def test_mismatched_copy_is_not_freed(self):
        build_legacy(self.path, keys=10)
        storage.PrintHistory(self.path)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE printed_ids SET printer='TAMPERED' "
                         "WHERE unique_id=?", (dedup.KEY_PREFIX + "serial:SN-0003",))
            conn.commit()
        finally:
            conn.close()
        storage.PrintHistory(self.path)
        kept = query(self.path, "SELECT name FROM sqlite_master "
                                "WHERE type='table' AND name='printed_ids_old'")
        self.assertEqual(len(kept), 1, "نسخهٔ ناهمخوان نباید حذف شود")

    def test_condition_keys_migration_works_after_packing(self):
        """کلیدهای ترکیبیِ قدیمی باید بعد از تبدیل هم بشکنند (قابلیت ضدتکرار)."""
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("CREATE TABLE printed_ids(unique_id TEXT PRIMARY KEY, "
                         "printed_at TEXT NOT NULL, printer TEXT, status TEXT, filename TEXT)")
            conn.execute("INSERT INTO printed_ids VALUES(?,?,?,?,?)",
                         ("SN-9|01/05/26|08:00:00", "2026-01-05T08:00:00", "P", "PASS", "a.txt"))
            conn.commit()
        finally:
            conn.close()
        history = storage.PrintHistory(self.path)
        self.assertEqual(history.packed_keys["status"], "packed")
        ids = {row["unique_id"] for row in query(self.path, "SELECT unique_id FROM printed_ids")}
        self.assertIn("SN-9|01/05/26|08:00:00", ids, "کلید اصلی گم شد")
        self.assertTrue(any(key.startswith("g:") for key in ids),
                        "کلیدهای شرطِ تازه ساخته نشدند: %s" % sorted(ids))
        # و نسخهٔ قبلی در اجرای بعدی آزاد می‌شود (کلیدهای تازه مانع نمی‌شوند)
        storage.PrintHistory(self.path)
        self.assertEqual(query(self.path, "SELECT name FROM sqlite_master "
                                          "WHERE type='table' AND name='printed_ids_old'"), [])


class TestAntiDuplicateStillWorks(PackBase):
    def test_print_then_duplicate_is_still_detected(self):
        history = storage.PrintHistory(self.path)
        history.record_printed("SN-1|01/05/26|08:00:00", "a.txt", "PASS", "POSTEK",
                               user="admin", keys=("g:serial:SN-1", "g:file:a.txt"))
        self.assertTrue(history.is_printed("SN-1|01/05/26|08:00:00"))
        self.assertTrue(history.is_printed("g:serial:SN-1"))
        self.assertTrue(history.is_duplicate("SN-1|01/05/26|08:00:00"))
        self.assertFalse(history.is_printed("never-printed"))
        self.assertEqual(len(query(self.path, "SELECT * FROM printed_ids")), 3)

    def test_reprinting_the_same_key_stays_idempotent(self):
        history = storage.PrintHistory(self.path)
        for _ in range(3):
            history.record_printed("same-key", "a.txt", "PASS", "POSTEK", user="admin")
        self.assertEqual(len(query(self.path, "SELECT * FROM printed_ids")), 1,
                         "کلیدِ تکراری باید یک ردیف بماند")
        self.assertEqual(len(query(self.path, "SELECT * FROM events")), 3,
                         "رویدادها مثل قبل ثبت می‌شوند")

    def test_legacy_keys_keep_working_after_conversion(self):
        build_legacy(self.path, keys=5)
        history = storage.PrintHistory(self.path)
        self.assertTrue(history.is_printed(dedup.KEY_PREFIX + "serial:SN-0002"),
                        "کلیدِ قدیمی بعد از تبدیل پیدا نشد")
        self.assertFalse(history.is_printed(dedup.KEY_PREFIX + "serial:SN-9999"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
