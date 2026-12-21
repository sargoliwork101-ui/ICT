# -*- coding: utf-8 -*-
import csv
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

from storage import PrintHistory


class TestPrintHistory(unittest.TestCase):
    def setUp(self):
        self.db = helpers.temp_db_path()
        self.history = PrintHistory(self.db)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def test_record_and_dedup(self):
        uid = "01/05/26 07:28:43"
        self.assertFalse(self.history.is_printed(uid))
        self.history.record_printed(uid, "f.txt", "PASS", "PRN1")
        self.assertTrue(self.history.is_printed(uid))

    def test_failed_is_not_printed(self):
        uid = "01/05/26 08:00:00"
        self.history.record_event(uid, "f.txt", "FAIL", "failed", "PRN1", "كاغذ تمام شد")
        self.assertFalse(self.history.is_printed(uid))

    def test_history_search(self):
        self.history.record_printed("ID1", "Board_A.txt", "PASS", "PRN1")
        self.history.record_event("ID2", "Board_B.txt", "FAIL", "failed", "PRN1", "error")
        rows = self.history.history(search="Board_B")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["unique_id"], "ID2")

    def test_export_csv(self):
        self.history.record_printed("ID9", "Board_X.txt", "PASS", "PRN1")
        out = self.db + ".csv"
        self.history.export_csv(out)
        with open(out, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertTrue(any(r["unique_id"] == "ID9" for r in rows))
        os.unlink(out)

    def test_kv_roundtrip(self):
        self.history.set_kv("folder", r"D:\ICT\Incoming")
        self.assertEqual(self.history.get_kv("folder"), r"D:\ICT\Incoming")
        self.history.set_kv("folder", r"C:\new")
        self.assertEqual(self.history.get_kv("folder"), r"C:\new")

    def test_stats(self):
        self.history.record_printed("ID1", "a.txt", "PASS", "P")
        self.history.record_event("ID1", "a.txt", "PASS", "duplicate", "P", "")
        self.history.record_event("ID2", "b.txt", "FAIL", "failed", "P", "x")
        s = self.history.stats()
        self.assertEqual(s["printed"], 1)
        self.assertEqual(s["failed"], 1)
        self.assertEqual(s["duplicates"], 1)



class TestStatsPeriod147(unittest.TestCase):
    """۱.۴۷.۰ — «این تعداد روزبه‌روز از صفر شروع بشه و بازه‌اش در تنظیمات باشد؛
    دیفالت ۱ روز» + تفکیک «چند تاش PASS، چند تاش FAIL، چند تاش شاهد»."""

    def setUp(self):
        import storage
        self.storage = storage
        self.db = helpers.temp_db_path()
        self.history = PrintHistory(self.db)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def _add(self, status, result="printed", user="admin"):
        self.history.record_event("U" + str(id(object())), "f.txt", status, result,
                                  "PRN1", "", user=user)

    def test_default_period_is_one_day(self):
        self.assertEqual(self.history.period_days(), 1)
        self.assertEqual(self.storage.DEFAULT_PERIOD, 1)

    def test_period_choices_include_week_and_month(self):
        values = [value for value, _label in self.storage.PERIOD_CHOICES]
        self.assertEqual(values, [1, 7, 30, 0])

    def test_period_is_saved_and_normalized(self):
        self.assertEqual(self.history.set_period_days(7), 7)
        self.assertEqual(self.history.period_days(), 7)
        # مقدار نامعتبر ← پیش‌فرض (نه خطا)
        self.assertEqual(self.history.set_period_days("abc"), 1)
        self.assertEqual(self.history.set_period_days(3), 1)
        # ارقام فارسی هم فهمیده می‌شوند (۳۰ = 30) — مثل بقیهٔ عددهای برنامه
        self.assertEqual(self.history.set_period_days("۳۰"), 30)

    def test_period_starts_at_midnight_so_daily_count_resets(self):
        from datetime import datetime
        since = self.storage.period_since(1, now=datetime(2026, 12, 9, 23, 30))
        self.assertEqual(since, "2026-12-09T00:00:00")
        week = self.storage.period_since(7, now=datetime(2026, 12, 9, 8, 0))
        self.assertEqual(week, "2026-12-03T00:00:00")
        self.assertIsNone(self.storage.period_since(0))

    def test_counts_split_pass_fail_and_witness(self):
        self._add("PASS")
        self._add("PASS")
        self._add("FAIL")
        self._add("WITNESS", result="witness")
        self._add("PASS", result="failed")
        self._add("PASS", result="duplicate")
        stats = self.history.stats()
        self.assertEqual(stats["pass_printed"], 2)
        self.assertEqual(stats["fail_printed"], 1)
        self.assertEqual(stats["printed"], 3)
        self.assertEqual(stats["witness"], 1)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(stats["total"], 6)
        self.assertEqual(stats["days"], 1)

    def test_old_events_fall_outside_the_period(self):
        # رویداد قدیمی (ماه‌ها پیش) مستقیم در دیتابیس
        import sqlite3
        with sqlite3.connect(self.db) as conn:
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer,"
                         " detail, created_at, user) VALUES(?,?,?,?,?,?,?,?)",
                         ("OLD", "old.txt", "PASS", "printed", "PRN1", "",
                          "2026-01-01T08:00:00", "admin"))
        self._add("PASS")
        self.assertEqual(self.history.stats(days=1)["pass_printed"], 1)
        self.assertEqual(self.history.stats(days=0)["pass_printed"], 2)
        self.assertEqual(self.history.stats(days=7)["pass_printed"], 1)



class TestUserProfile147(unittest.TestCase):
    """۱.۴۷.۰ — «می‌خوام بتونم کاربر رو کامل ترک کنم»: پروندهٔ هر کاربر."""

    def setUp(self):
        self.db = helpers.temp_db_path()
        self.history = PrintHistory(self.db)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def test_counts_only_that_user(self):
        self.history.record_printed("A1", "a.txt", "PASS", "PRN1", user="admin")
        self.history.record_printed("A2", "b.txt", "PASS", "PRN1", user="admin")
        self.history.record_event("A3", "c.txt", "FAIL", "printed", "PRN1", "", user="admin")
        self.history.record_event("B1", "d.txt", "PASS", "failed", "PRN1", "", user="nina")
        self.history.record_event("W1", "", "WITNESS", "witness", "PRN1", "", user="admin")
        profile = self.history.user_profile("admin")
        self.assertEqual(profile["pass_printed"], 2)
        self.assertEqual(profile["fail_printed"], 1)
        self.assertEqual(profile["tests"], 3)
        self.assertEqual(profile["witness"], 1)
        self.assertEqual(profile["failed"], 0)
        self.assertEqual(profile["total_events"], 4)
        self.assertEqual(self.history.user_profile("nina")["failed"], 1)

    def test_profile_has_recent_rows_printers_and_days(self):
        self.history.record_printed("A1", "a.txt", "PASS", "POSTEK", user="admin")
        self.history.record_printed("A2", "b.txt", "PASS", "PDF", user="admin")
        profile = self.history.user_profile("admin", recent_days=7)
        self.assertEqual(len(profile["recent"]), 2)
        self.assertEqual({row["printer"] for row in profile["printers"]}, {"POSTEK", "PDF"})
        self.assertEqual(len(profile["recent_days"]), 7)
        self.assertEqual(sum(day["count"] for day in profile["recent_days"]), 2)

    def test_unknown_user_is_empty_not_an_error(self):
        profile = self.history.user_profile("ghost")
        self.assertEqual(profile["tests"], 0)
        self.assertEqual(profile["total_events"], 0)
        self.assertEqual(profile["recent"], [])

    def test_profile_returns_more_than_12_rows_across_days_and_case_insensitive(self):
        with sqlite3.connect(self.history.db_path) as conn:
            for i in range(16):
                day = "2026-12-16" if i >= 4 else "2026-12-10"
                user_name = "Admin" if i == 0 else "admin"
                conn.execute(
                    "INSERT INTO events(unique_id, filename, status, result, printer, detail, "
                    "created_at, user) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                    (f"U-{i % 10}", f"f{i}.txt", "FAIL" if i == 1 else "PASS", "printed",
                     "POSTEK", "", f"{day}T10:{i:02d}:00", user_name))
        profile = self.history.user_profile("admin", since=None)
        self.assertEqual(profile["total_events"], 16)
        self.assertEqual(len(profile["recent"]), 16)
        self.assertEqual(profile["unique_ids"], 10)
        self.assertEqual({row["created_at"][:10] for row in profile["recent"]},
                         {"2026-12-10", "2026-12-16"})
        self.assertEqual(profile["fail_printed"], 1)
        self.assertEqual(profile["pass_printed"], 15)


if __name__ == "__main__":
    unittest.main()



class TestLegacyFailLinesRemainUntouched(unittest.TestCase):
    def test_schema_addition_does_not_backfill_existing_server_rows(self):
        db_path = helpers.temp_db_path()
        try:
            with sqlite3.connect(db_path) as conn:
                conn.execute("""CREATE TABLE fail_lines(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_name TEXT NOT NULL, serial TEXT NOT NULL DEFAULT '',
                    run_date TEXT NOT NULL DEFAULT '', run_time TEXT NOT NULL DEFAULT '',
                    line_no INTEGER NOT NULL DEFAULT 0,
                    step TEXT, board TEXT, type TEXT, device TEXT, ideal TEXT,
                    ch_p TEXT, ch_n TEXT, lc TEXT, std TEXT,
                    t_p TEXT, t_n TEXT, meas TEXT, error_pct TEXT, result TEXT,
                    UNIQUE(file_name, line_no))""")
                conn.execute("INSERT INTO fail_lines(file_name, serial, run_date, run_time, "
                             "line_no, step, board, type, device, ideal, ch_p, ch_n, lc, std, "
                             "t_p, t_n, meas, error_pct, result) "
                             "VALUES('legacy.txt', 'SN-OLD', '01/05/26', '12:00:00', 1, "
                             "'1', '1', 'R', 'R1', '10K', '20', '20', 'B1', '10K', "
                             "'20', '20', '10K', '0%', 'PASS')")
            history = PrintHistory(db_path)
            # نه backfill و نه خواندن از جدول قدیمی: فقط جدول v2 برای آینده است.
            self.assertEqual(history.fail_lines_for_serial("SN-OLD"), [])
            with sqlite3.connect(db_path) as conn:
                old = conn.execute("SELECT file_name, serial FROM fail_lines").fetchall()
            self.assertEqual(old, [("legacy.txt", "SN-OLD")])
            history.record_fail_lines({"filename": "new.txt", "serial": "SN-NEW",
                                       "source_folder": "Line-New", "date": "01/06/26",
                                       "time": "13:00:00"}, TestFailLines.LINES)
            new = history.fail_lines_for_serial("SN-NEW")
            self.assertEqual(len(new), len(TestFailLines.LINES))
            self.assertEqual(new[0]["source_folder"], "Line-New")
        finally:
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(db_path + suffix)
                except OSError:
                    pass


class TestFailLines(unittest.TestCase):
    """لاگ خطاها: هر خطا یک رکورد جدا؛ اتصال به دور با نام فایل (۱.۶۶.۵۷)."""

    LINES = [
        {"step": "1", "board": "1", "type": "R", "device": "RA1",
         "ideal": "4.7K", "ch_p": "397", "ch_n": "391", "lc": "A1",
         "std": "4.661K", "t_p": "10", "t_n": "10", "meas": "4.661K",
         "error_pct": "0%", "result": "PASS"},
        {"step": "3", "board": "1", "type": "C", "device": "C1",
         "ideal": "50n", "ch_p": "397", "ch_n": "381", "lc": "A1",
         "std": "100n", "t_p": "20", "t_n": "20", "meas": "50n",
         "error_pct": "-50%", "result": "FAIL"},
    ]

    def setUp(self):
        self.db = helpers.temp_db_path()
        self.history = PrintHistory(self.db)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    @staticmethod
    def _parsed():
        return {"filename": "b1_260105_191808.txt", "serial": "SN-9",
                "date": "01/05/26", "time": "19:18:08"}

    def test_record_and_read_by_serial(self):
        count = self.history.record_fail_lines(self._parsed(), self.LINES)
        self.assertEqual(count, 2)
        rows = self.history.fail_lines_for_serial("SN-9")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["report_name"], "b1_260105_191808.txt")
        self.assertEqual(rows[0]["source_folder"], "")
        self.assertIn("board", rows[0])
        self.assertIn("lc", rows[0])
        self.assertEqual([r["line_no"] for r in rows], [0, 1])
        self.assertEqual(rows[1]["device"], "C1")
        self.assertEqual(rows[1]["error_pct"], "-50%")
        self.assertEqual(rows[0]["run_date"], "01/05/26")
        self.assertEqual(rows[0]["run_time"], "19:18:08")
        self.assertEqual(self.history.fail_lines_for_serial("SN-OTHER"), [])

    def test_recording_same_file_twice_does_not_duplicate(self):
        self.history.record_fail_lines(self._parsed(), self.LINES)
        self.history.record_fail_lines(self._parsed(), self.LINES)
        self.assertEqual(len(self.history.fail_lines_for_serial("SN-9")), 2)

    def test_same_barcode_and_filename_in_different_folders_are_kept_separate(self):
        first = dict(self._parsed(), source_folder="Line-A")
        second = dict(self._parsed(), source_folder="Line-B")
        self.history.record_fail_lines(first, self.LINES)
        self.history.record_fail_lines(second, self.LINES)
        rows = self.history.fail_lines_for_serial("SN-9")
        self.assertEqual(len(rows), 4)
        self.assertEqual({row["source_folder"] for row in rows}, {"Line-A", "Line-B"})
        unique = self.history.unique_fail_lines_for_serial("SN-9")
        self.assertEqual(len(unique), 4)  # folder is part of the identity

    def test_unique_report_rows_merge_same_error_across_distinct_run_times(self):
        first = self._parsed()
        self.history.record_fail_lines(first, self.LINES)
        second = dict(first, filename="b1_260105_191909.txt", time="19:19:09")
        changed_lines = [dict(self.LINES[0]), dict(self.LINES[1])]
        changed_lines[1]["meas"] = "52n"
        self.history.record_fail_lines(second, changed_lines)

        # لاگ خام هر دو دور کامل و جدا باقی می‌ماند.
        self.assertEqual(len(self.history.fail_lines_for_serial("SN-9")), 4)
        unique = self.history.unique_fail_lines_for_serial("SN-9")
        self.assertEqual(len(unique), 3)
        repeated = next(row for row in unique if row["device"] == "RA1")
        self.assertEqual(repeated["repeat_count"], 2)
        self.assertEqual(repeated["file_name"], second["filename"])
        self.assertEqual(repeated["run_time"], second["time"])
        self.assertEqual(len({row["serial"] for row in unique}), 1)

    def test_ten_runs_with_different_errors_keep_ten_records_each(self):
        for index in range(3):
            parsed = {"filename": f"SN-9_260105_1918{index:02d}.txt",
                      "serial": "SN-9", "date": "01/05/26",
                      "time": f"19:18:{index:02d}"}
            self.history.record_fail_lines(parsed, self.LINES)
        rows = self.history.fail_lines_for_serial("SN-9")
        self.assertEqual(len(rows), 6)            # ۳ دور × ۲ خطا
        files = {r["file_name"] for r in rows}
        self.assertEqual(len(files), 3)           # هر دور با نام خودش جدا
