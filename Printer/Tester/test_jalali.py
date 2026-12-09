# -*- coding: utf-8 -*-
"""تست تاریخ شمسی (`jalali.py`) — تبدیل دقیق، قالب‌بندی و رفتار ایمن.

چرا این فایل؟ تاریخ‌ها در سه پنجره نمایش داده می‌شوند؛ اگر تبدیل یکی‌شان غلط باشد
کاربر تاریخ اشتباه می‌بیند. این‌جا با تاریخ‌های مرجع (نوروزها، سال کبیسه، امروز)
سنجیده می‌شود.
"""
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: F401,E402

import jalali   # noqa: E402


class ConversionTest(unittest.TestCase):
    def test_known_norouz_dates(self):
        # ۱ فروردین هر سال
        self.assertEqual(jalali.to_jalali(2026, 3, 21), (1405, 1, 1))
        self.assertEqual(jalali.to_jalali(2025, 3, 21), (1404, 1, 1))
        self.assertEqual(jalali.to_jalali(2024, 3, 20), (1403, 1, 1))
        self.assertEqual(jalali.to_jalali(2023, 3, 21), (1402, 1, 1))

    def test_today_reference(self):
        # ۲۰۲۶-۱۲-۰۹ = ۱۸ آذر ۱۴۰۵ (تاریخ مرجعِ همین نسخه)
        self.assertEqual(jalali.to_jalali(2026, 12, 9), (1405, 9, 18))

    def test_old_date(self):
        self.assertEqual(jalali.to_jalali(2000, 1, 1), (1378, 10, 11))

    def test_last_day_of_year(self):
        # ۲۹ اسفند ۱۴۰۴ = ۲۰۲۶-۰۳-۲۰
        self.assertEqual(jalali.to_jalali(2026, 3, 20), (1404, 12, 29))

    def test_leap_year_1403(self):
        # ۱۴۰۳ کبیسه است: ۳۰ اسفند = ۲۰۲۵-۰۳-۲۰
        self.assertEqual(jalali.to_jalali(2025, 3, 20), (1403, 12, 30))


class FormatTest(unittest.TestCase):
    def test_format_date(self):
        self.assertEqual(jalali.format_date("2026-12-09T09:38:17"), "۱۴۰۵/۰۹/۱۸")

    def test_format_datetime(self):
        self.assertEqual(jalali.format_datetime("2026-12-09T09:38:17"),
                         "۱۴۰۵/۰۹/۱۸ — ۰۹:۳۸")

    def test_format_long(self):
        self.assertEqual(jalali.format_long("2026-12-09"), "۱۸ آذر ۱۴۰۵")

    def test_weekday(self):
        self.assertEqual(jalali.weekday("2026-12-09"), "چهارشنبه")
        self.assertEqual(jalali.weekday("2026-12-11"), "جمعه")

    def test_persian_digits(self):
        self.assertEqual(jalali.fa_digits("1405/09/18"), "۱۴۰۵/۰۹/۱۸")

    def test_invalid_inputs_are_dash(self):
        for value in (None, "", "   ", "نامعتبر", 12345):
            self.assertEqual(jalali.format_date(value), "—")
            self.assertEqual(jalali.format_datetime(value), "—")

    def test_datetime_object_and_other_formats(self):
        moment = datetime(2026, 12, 9, 13, 8, 0)
        self.assertEqual(jalali.format_date(moment), "۱۴۰۵/۰۹/۱۸")
        self.assertEqual(jalali.format_datetime("2026-12-09 13:08"), "۱۴۰۵/۰۹/۱۸ — ۱۳:۰۸")
        self.assertEqual(jalali.format_date("2026/12/09"), "۱۴۰۵/۰۹/۱۸")

    def test_iso_with_microseconds(self):
        self.assertEqual(jalali.format_date("2026-12-09T09:38:17.123456"), "۱۴۰۵/۰۹/۱۸")

    def test_now_and_timestamp(self):
        now = jalali.now_text()
        self.assertIn("۱۴۰", now)
        self.assertIn("—", now)
        stamp = jalali.timestamp()
        self.assertRegex(stamp, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
        # همان لحظه به شمسی برمی‌گردد
        self.assertIn("۱۴۰", jalali.format_datetime(stamp))


class CalendarRuleTest(unittest.TestCase):
    def test_months_are_persian(self):
        self.assertEqual(jalali.MONTHS[0], "فروردین")
        self.assertEqual(jalali.MONTHS[8], "آذر")
        self.assertEqual(len(jalali.MONTHS), 12)

    def test_weekdays_start_with_saturday(self):
        self.assertEqual(jalali.WEEKDAYS[0], "شنبه")
        self.assertEqual(len(jalali.WEEKDAYS), 7)

    def test_every_day_of_a_year_maps_uniquely(self):
        """۳۶۵ روز متوالی نباید هیچ تاریخ شمسی تکراری بسازد."""
        seen = set()
        start = datetime(2026, 1, 1).toordinal()
        for offset in range(365):
            day = datetime.fromordinal(start + offset)
            jy, jm, jd = jalali.to_jalali(day.year, day.month, day.day)
            self.assertTrue(1 <= jm <= 12)
            self.assertTrue(1 <= jd <= 31)
            seen.add((jy, jm, jd))
        self.assertEqual(len(seen), 365)


if __name__ == "__main__":
    unittest.main(verbosity=2)
