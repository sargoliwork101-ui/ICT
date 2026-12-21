#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تسترِ «جمع روزانه» (`stats_daily`) — مرحلهٔ ۵ نقشهٔ دیتابیس (۱.۶۶.۱۱۴).

خواستهٔ صاحب پروژه: «عملکرد، منطق و ظاهر اصلاً نباید تغییر کنه · فقط بهینه کنیم ·
داده‌ها برام مهمه». پس این جدول فقط یک **کش** است و قاعدهٔ طلایی این است:

    هر عددی که از جمع روزانه خوانده می‌شود، باید **مو‌به‌مو** همان عددی باشد که
    از تاریخچهٔ خام درمی‌آمد؛ و اگر کش به‌روز نباشد، خواندن باید به تاریخچهٔ خام
    برگردد (عددِ نادرست هرگز نمایش داده نمی‌شود).

تست‌ها همین دو چیز را روی کدِ واقعی می‌سنجند.

اجرا:  python3 Printer/Tester/test_db_stats_daily.py -v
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

import storage   # noqa: E402

DAYS = ("2026-05-01", "2026-05-02", "2026-05-03")


def raw_scalar(path, sql, params=()):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def seed_raw(path, rows):
    """رویدادها را با SQL خام می‌نویسد (یعنی از مسیرِ برنامه رد نمی‌شوند)."""
    conn = sqlite3.connect(path)
    try:
        conn.executemany(
            "INSERT INTO events(unique_id, filename, status, result, printer, detail, "
            "created_at, user) VALUES(?,?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()


def make_rows(count=120):
    rows = []
    for index in range(count):
        rows.append((
            "uid-%03d" % index,
            "Board_%d.txt" % index,
            "PASS" if index % 3 else "FAIL",
            "printed" if index % 4 else ("failed" if index % 2 else "witness"),
            "POSTEK" if index % 2 else "ZEBRA",
            "",
            "%sT09:%02d:00" % (DAYS[index % len(DAYS)], index % 60),
            "admin" if index % 3 else "Operator",
        ))
    return rows


class StatsDailyBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")
        self.history = storage.PrintHistory(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def profile_keys(self, profile):
        return {key: profile[key] for key in
                ("pass_printed", "fail_printed", "witness", "failed", "duplicates",
                 "tests", "total_events", "unique_ids", "first_at", "last_at")}


class TestRollupMatchesHistory(StatsDailyBase):
    def _raw_profile(self, username, since=None):
        """پرونده را با مسیرِ خام می‌سازد (کش را موقتاً نادیده می‌گیریم)."""
        real = storage.PrintHistory._daily_is_ready
        storage.PrintHistory._daily_is_ready = lambda self: False
        try:
            return self.history.user_profile(username, since=since)
        finally:
            storage.PrintHistory._daily_is_ready = real

    def setUp(self):
        super().setUp()
        seed_raw(self.path, make_rows(120))
        # باز کردنِ دوباره = ساختِ جمع روزانه از تاریخچه
        self.history = storage.PrintHistory(self.path)

    def test_cache_is_ready_after_opening(self):
        self.assertTrue(self.history._daily_is_ready(),
                        "جمع روزانه بعد از بازکردن آماده نشد: %s" % self.history.daily_report)
        self.assertEqual(self.history.daily_report["status"], "current")

    def test_every_number_matches_the_raw_path(self):
        for user in ("admin", "operator"):        # operator با حرف بزرگ ذخیره شده
            fast = self.profile_keys(self.history.user_profile(user))
            slow = self.profile_keys(self._raw_profile(user))
            self.assertEqual(fast, slow, "عددهای جمع روزانه با تاریخچه یکی نیست: " + user)
            self.assertGreater(fast["total_events"], 0)

    def test_daily_chart_matches_the_raw_path(self):
        for user in ("admin", "operator"):
            fast = [row["count"] for row in self.history.user_profile(user)["recent_days"]]
            slow = [row["count"] for row in self._raw_profile(user)["recent_days"]]
            self.assertEqual(fast, slow, "نمودار روزانه یکی نیست: " + user)

    def test_printers_match_the_raw_path(self):
        fast = self.history.user_profile("admin")["printers"]
        slow = self._raw_profile("admin")["printers"]
        self.assertEqual(fast, slow)

    def test_recent_rows_are_identical(self):
        fast = self.history.user_profile("admin")["recent"]
        slow = self._raw_profile("admin")["recent"]
        self.assertEqual(fast, slow, "۵۰۰ رویداد آخر باید عیناً یکی باشند")

    def test_since_filter_matches_the_raw_path(self):
        since = DAYS[-1] + "T00:00:00"
        fast = self.profile_keys(self.history.user_profile("admin", since=since))
        slow = self.profile_keys(self._raw_profile("admin", since=since))
        self.assertEqual(fast, slow, "با بازهٔ زمانی هم باید یکی باشد")

    def test_mid_day_range_falls_back_and_stays_exact(self):
        """برشِ وسطِ روز را کشِ روزانه نمی‌تواند بدهد → باید از تاریخچه بخواند."""
        since = DAYS[-1] + "T10:00:00"
        fast = self.profile_keys(self.history.user_profile("admin", since=since))
        slow = self.profile_keys(self._raw_profile("admin", since=since))
        self.assertEqual(fast, slow, "برشِ وسطِ روز باید مو‌به‌مو مثل تاریخچه باشد")

    def test_cache_never_changes_stored_history(self):
        before = raw_scalar(self.path, "SELECT COUNT(*) FROM events")
        self.history._refresh_stats_daily()
        self.assertEqual(raw_scalar(self.path, "SELECT COUNT(*) FROM events"), before,
                         "ساختِ کش نباید ردیف‌های تاریخچه را دست بزند")


class TestFallbackWhenCacheIsBehind(StatsDailyBase):
    def test_rows_added_outside_the_app_fall_back_to_history(self):
        """ردیف‌هایی که با SQL خام اضافه شوند، کش را به‌هم می‌زنند → مسیر خام."""
        self.history.record_event("a1", "f.txt", "PASS", "printed", printer="P", user="admin")
        self.assertTrue(self.history._daily_is_ready())
        seed_raw(self.path, [("late1", "f.txt", "FAIL", "failed", "P", "",
                              DAYS[0] + "T12:00:00", "admin")])
        self.assertFalse(self.history._daily_is_ready(),
                         "با ردیفِ تازهٔ بیرون از برنامه، کش نباید «آماده» بماند")
        profile = self.history.user_profile("admin")
        self.assertEqual(profile["total_events"], 2,
                         "عدد باید از تاریخچهٔ خام خوانده شود (نه کشِ عقب‌مانده)")

    def test_reopening_catches_up_and_numbers_stay_right(self):
        self.history.record_event("a2", "f.txt", "PASS", "printed", printer="P", user="admin")
        seed_raw(self.path, [("late2", "f.txt", "FAIL", "failed", "P", "",
                              DAYS[0] + "T12:30:00", "admin")])
        again = storage.PrintHistory(self.path)
        self.assertTrue(again._daily_is_ready(), "بازکردنِ دوباره باید کش را به‌روز کند")
        self.assertEqual(again.user_profile("admin")["total_events"], 2)

    def test_partial_backfill_is_resumable(self):
        seed_raw(self.path, make_rows(300))
        history = storage.PrintHistory(self.path)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("DELETE FROM stats_daily")
            conn.execute("DELETE FROM stats_meta")
            conn.commit()
        finally:
            conn.close()
        first = history._refresh_stats_daily(batch=50, limit=120)
        self.assertEqual(first["status"], "partial", first)
        self.assertGreater(first["pending"], 0)
        self.assertFalse(history._daily_is_ready())
        # عدد در این حالت از تاریخچهٔ خام می‌آید و درست است
        self.assertEqual(history.user_profile("admin")["total_events"],
                         raw_scalar(self.path, "SELECT COUNT(*) FROM events "
                                               "WHERE LOWER(user)='admin'"))
        # ادامه تا پایان
        for _ in range(10):
            report = history._refresh_stats_daily(batch=50, limit=120)
            if report["status"] == "current":
                break
        self.assertEqual(report["status"], "current", report)
        self.assertTrue(history._daily_is_ready())
        self.assertEqual(history.user_profile("admin")["total_events"],
                         raw_scalar(self.path, "SELECT COUNT(*) FROM events "
                                               "WHERE LOWER(user)='admin'"))

    def test_clearing_history_clears_the_cache(self):
        self.history.record_printed("k1", "f.txt", "PASS", "POSTEK", user="admin")
        self.assertTrue(self.history._daily_is_ready())
        self.history.clear_history()
        self.assertEqual(raw_scalar(self.path, "SELECT COUNT(*) FROM stats_daily"), 0,
                         "با پاک‌شدنِ تاریخچه، کش هم باید صفر شود")
        profile = self.history.user_profile("admin")
        self.assertEqual(profile["total_events"], 0)
        self.assertEqual(profile["tests"], 0)


class TestCacheTracksEveryWrite(StatsDailyBase):
    def test_each_write_updates_the_cache_in_the_same_transaction(self):
        for index in range(5):
            self.history.record_event("w%d" % index, "f.txt", "PASS", "printed",
                                      printer="POSTEK", user="admin")
        self.assertTrue(self.history._daily_is_ready(),
                        "با هر نوشتن باید نشانگرِ کش جلو برود")
        self.assertEqual(self.history.user_profile("admin")["tests"], 5)

    def test_all_result_kinds_are_counted(self):
        self.history.record_event("p1", "f.txt", "PASS", "printed", user="admin")
        self.history.record_event("f1", "f.txt", "FAIL", "failed", user="admin")
        self.history.record_event("d1", "f.txt", "PASS", "duplicate", user="admin")
        self.history.record_event("w1", "f.txt", "PASS", "witness", user="admin")
        profile = self.history.user_profile("admin")
        self.assertEqual((profile["pass_printed"], profile["failed"],
                          profile["duplicates"], profile["witness"]), (1, 1, 1, 1))

    def test_witness_and_failed_paths_are_in_the_daily_chart(self):
        self.history.record_event("w2", "f.txt", "PASS", "witness", user="admin")
        self.history.record_event("f2", "f.txt", "FAIL", "failed", user="admin")
        chart = self.history.user_profile("admin")["recent_days"]
        self.assertEqual(sum(row["count"] for row in chart), 1,
                         "نمودار فقط چاپ‌ها/شاهدها را می‌شمارد (مثل قبل)")

    def test_empty_user_is_counted_under_empty_name(self):
        self.history.record_event("e1", "f.txt", "PASS", "printed", user="")
        self.assertEqual(self.history.user_profile("")["tests"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
