#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ «هیچ داده‌ای خودبه‌خود پاک نمی‌شود» — تصمیم ۱.۶۶.۱۱۵.

تصمیمِ صاحب پروژه (سناریوی نگهداری، مرحلهٔ ۶ نقشهٔ دیتابیس):

    «تا ابد نگه دار» — یعنی هیچ خطِ اندازه‌گیری و هیچ ردیفِ تاریخچه‌ای
    بر اساسِ تاریخ پاک نشود. حذف فقط وقتی رخ می‌دهد که خودِ کاربر
    («پاک‌کردن تاریخچه» / «حذف کاربر») یا بازپردازشِ همان گزارشِ تکراری
    در میان باشد.

این فایل همان تصمیم را با اجرای واقعیِ کد می‌سنجد: دادهٔ خیلی قدیمی می‌سازیم،
برنامه را چند بار باز می‌کنیم، کارهای روزمره (چاپ، آمار، پرونده، مهاجرت‌ها،
پشتیبان) را انجام می‌دهیم و بعد می‌شماریم که هنوز سرِ جایش است.

اجرا:  python3 Printer/Tester/test_db_retention_forever.py -v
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

import auth      # noqa: E402
import backup    # noqa: E402
import storage   # noqa: E402

OLD = "2018-03-04T07:08:09"          # هفت سال پیش — خیلی قدیمی‌تر از هر سیاستی
ANCIENT = "2015-01-01T00:00:00"      # ده سال پیش


def query(path, sql, params=()):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def scalar(path, sql, params=()):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


class RetentionForever(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")
        self.history = storage.PrintHistory(self.path)
        self.users = auth.UserStore(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- کمکی‌ها ---------------------------------------------------------
    def _old_report(self, name="OLD-1"):
        """یک گزارش FAIL با سه خط در سال ۲۰۱۸ می‌سازد."""
        formatted = {"filename": name, "serial": "SN-OLD", "date": "03/04/18",
                     "time": "07:08:09", "source_folder": "D:/old"}
        lines = [{"step": "1", "board": "B1", "result": "FAIL", "meas": "1.2"},
                 {"step": "2", "board": "B2", "result": "FAIL", "meas": "3.4"},
                 {"step": "3", "board": "B3", "result": "PASS", "meas": "5.6"}]
        self.history.record_fail_lines(formatted, lines)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE fail_runs SET created_at=? WHERE report_name=?",
                         (OLD, name))
            conn.commit()
        finally:
            conn.close()

    def _old_event(self, unique="old-event"):
        self.history.record_event(unique, "old.txt", "PASS", "printed",
                                  printer="POSTEK", user="admin")
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE events SET created_at=? WHERE unique_id=?", (OLD, unique))
            conn.execute("UPDATE stats_daily SET day=?", (OLD[:10],))   # کش هم قدیمی شود
            conn.commit()
        finally:
            conn.close()

    # --- تست‌ها -----------------------------------------------------------
    def test_old_fail_lines_survive_many_restarts(self):
        self._old_report()
        before = scalar(self.path, "SELECT COUNT(*) FROM fail_report_lines")
        for _ in range(5):
            storage.PrintHistory(self.path)
        self.assertEqual(scalar(self.path, "SELECT COUNT(*) FROM fail_report_lines"), before,
                         "خط‌های قدیمی با بالا آمدنِ برنامه کم شدند")

    def test_old_rows_survive_normal_activity(self):
        """چاپ‌های تازه، آمار، پرونده و مهاجرت‌ها نباید دادهٔ قدیمی را دست بزنند."""
        self._old_report()
        self._old_event()
        lines_before = query(self.path, "SELECT * FROM fail_report_lines ORDER BY id")
        events_before = scalar(self.path, "SELECT COUNT(*) FROM events")
        for index in range(10):
            self.history.record_printed("new-%d" % index, "n.txt", "PASS", "POSTEK",
                                        user="admin", keys=("g:serial:NEW-%d" % index,))
        self.history.stats()
        self.history.user_profile("admin")
        self.history.fail_lines_for_serial("SN-OLD")
        storage.PrintHistory(self.path)
        self.assertEqual(scalar(self.path, "SELECT COUNT(*) FROM events"), events_before + 10)
        self.assertEqual(query(self.path, "SELECT * FROM fail_report_lines ORDER BY id"),
                         lines_before, "خط‌های قدیمی عوض شدند")

    def test_dates_are_not_used_as_a_deletion_policy(self):
        """هیچ کلیدِ «نگهداری/آرشیو» در تنظیمات وجود ندارد (سیاست: نگهداریِ ابدی)."""
        self.history.set_kv("probe", "1")
        keys = {row["key"] for row in query(self.path, "SELECT key FROM kv")}
        banned = [key for key in keys
                  if any(word in key.lower() for word in ("retention", "archive", "expire"))]
        self.assertEqual(banned, [], "کلیدِ سیاستِ حذف پیدا شد: %s" % banned)
        self.assertEqual(query(self.path, "SELECT name FROM sqlite_master WHERE type='trigger'"
                                          " AND name LIKE '%delete%' AND name NOT LIKE '%unlink%'"),
                         [], "تریگرِ حذفِ خودکار نباید وجود داشته باشد")

    def test_ancient_data_is_still_readable(self):
        self._old_report("ANCIENT-1")
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE fail_runs SET created_at=? WHERE report_name='ANCIENT-1'",
                         (ANCIENT,))
            conn.commit()
        finally:
            conn.close()
        rows = self.history.fail_lines_for_serial("SN-OLD")
        self.assertEqual(len(rows), 3, "گزارشِ ده‌ساله باید کامل خوانده شود")
        self.assertEqual([row["meas"] for row in rows], ["1.2", "3.4", "5.6"])

    def test_backup_keeps_the_old_rows_too(self):
        self._old_report()
        target = os.path.join(self.tmp, "backups", "snapshot.db")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        created = backup.create(self.path, target, printer_module=None)
        self.assertTrue(created.get("ok"), created)
        info = backup.inspect(created["path"])
        self.assertTrue(info.get("ok"), info)
        self.assertIn("history", info)
        # خودِ فایلِ پشتیبان هم خط‌های قدیمی را دارد
        self.assertEqual(scalar(created["path"], "SELECT COUNT(*) FROM fail_report_lines"), 3,
                         "پشتیبان باید همهٔ خط‌های قدیمی را داشته باشد")

    def test_only_the_user_action_clears_history(self):
        """حذف فقط با درخواستِ صریحِ کاربر: «پاک‌کردن تاریخچه»."""
        self._old_report()
        self.assertGreater(scalar(self.path, "SELECT COUNT(*) FROM fail_runs"), 0)
        self.history.clear_history()          # فقط رویدادهای چاپ؛ خطاها دست‌نخورده
        self.assertEqual(scalar(self.path, "SELECT COUNT(*) FROM fail_report_lines"), 3,
                         "«پاک‌کردن تاریخچه» نباید خط‌های گزارش خرابی را پاک کند")


if __name__ == "__main__":
    unittest.main(verbosity=2)
