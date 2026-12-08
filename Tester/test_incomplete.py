# -*- coding: utf-8 -*-
"""
تست جریان «گزارش ناقص» (B4): نگه‌داشتن، نمایش جزئیات، تأیید/رد تکی و کلی با کاربر

اجرا: python -m unittest Tester.test_incomplete -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import make_temp_db, make_row, make_report

import scan_engine


def _pending_from_batch(db, batch):
    """دقیقاً همان کاری که اسکن انجام می‌دهد: گزارش‌های سالم ثبت، ناقص‌ها جمع‌آوری می‌شوند"""
    pending = []
    inserted = db.insert_batch_transactions(batch, incomplete_out=pending)
    return inserted, pending


class TestPendingLifecycle(unittest.TestCase):
    def setUp(self):
        scan_engine.PENDING_INCOMPLETE.clear()
        self.db = make_temp_db()

    def tearDown(self):
        scan_engine.PENDING_INCOMPLETE.clear()

    def _seed_pending(self):
        bad_row = make_row("3", "Q2", "FAIL", "??")
        ok_row = make_row("1", "R1", "PASS", 0.5)
        rows = [ok_row, bad_row]
        inserted, pending = _pending_from_batch(
            self.db,
            [(make_report("job.txt", "FAIL", "2025-12-07", "09:30:00", rows), rows)])
        assert inserted == 0
        scan_engine.PENDING_INCOMPLETE.extend(pending)

    def test_summaries_shape(self):
        self._seed_pending()
        summaries = scan_engine.get_pending_incomplete()
        self.assertEqual(len(summaries), 1)
        item = summaries[0]
        self.assertEqual(item["filename"], "job.txt")
        self.assertEqual(item["total_rows"], 2)
        self.assertEqual(item["ok_rows"], 1)
        self.assertEqual(item["rejected_rows"], 1)

    def test_detail_contains_issue_fields(self):
        self._seed_pending()
        detail = scan_engine.get_pending_incomplete_detail(0)
        self.assertEqual(detail["filename"], "job.txt")
        self.assertEqual(detail["date"], "2025-12-07")
        self.assertEqual(len(detail["issues"]), 1)
        issue = detail["issues"][0]
        self.assertEqual(issue["step"], "3")
        self.assertEqual(issue["device"], "Q2")
        self.assertEqual(issue["field"], "Error")
        self.assertEqual(issue["reason"], "عدد نیست")
        # بیرون از بازه → None
        self.assertIsNone(scan_engine.get_pending_incomplete_detail(5))

    def test_confirm_single_inserts_good_rows_only(self):
        self._seed_pending()
        result = scan_engine.confirm_pending_incomplete(index=0, db=self.db)
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(result["skipped_empty"], 0)
        # گزارش ثبت شد؛ فقط ردیف سالم داخلش هست
        reports = self.db.get_reports_for_api({"filename": "job.txt"})
        self.assertEqual(len(reports), 1)
        details = self.db.get_tests_for_report(reports[0]["id"])
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["device"], "R1")
        # لیست انتظار خالی شد
        self.assertEqual(scan_engine.get_pending_incomplete(), [])

    def test_confirm_all_inserts_every_pending(self):
        self._seed_pending()
        ok_row = make_row("9", "L5", "FAIL", 30.0, rtype="L")
        rows = [ok_row]
        inserted, pending = _pending_from_batch(
            self.db,
            [(make_report("job2.txt", "FAIL", "2025-12-07", "10:00:00", rows), rows)])
        # job2 سالم است و مستقیم ثبت شد، نه به لیست ناقص‌ها
        self.assertEqual(inserted, 1)
        self.assertEqual(pending, [])
        # گزارش بدون ردیف سالم (total_rows=0) هم باید در «تأیید همه» رد شود
        empty_pending = [{
            "report_data": make_report("empty.txt", "PASS", "2025-12-07", "11:00:00", []),
            "rows": [], "total_rows": 0, "ok_rows": 0,
            "issues": [],
        }]
        scan_engine.PENDING_INCOMPLETE.extend(empty_pending)
        result = scan_engine.confirm_pending_incomplete(db=self.db)
        self.assertEqual(result["inserted"], 1)          # فقط job.txt
        self.assertEqual(result["skipped_empty"], 1)     # empty.txt قابل ثبت نیست
        self.assertEqual(scan_engine.get_pending_incomplete(), [])
        reports = {r["filename"] for r in self.db.get_reports_for_api({})}
        self.assertIn("job.txt", reports)
        self.assertNotIn("empty.txt", reports)

    def test_confirm_invalid_index_raises(self):
        self._seed_pending()
        with self.assertRaises(ValueError):
            scan_engine.confirm_pending_incomplete(index=7, db=self.db)
        # بعد از خطا، لیست دست‌نخورده می‌ماند
        self.assertEqual(len(scan_engine.get_pending_incomplete()), 1)

    def test_discard_single_and_all(self):
        self._seed_pending()
        result = scan_engine.discard_pending_incomplete(index=0)
        self.assertEqual(result["discarded"], 1)
        self.assertEqual(self.db.get_reports_count({}), 0)  # هیچ چیزی ثبت نشد
        self.assertEqual(scan_engine.get_pending_incomplete(), [])

        self._seed_pending()
        result = scan_engine.discard_pending_incomplete()
        self.assertEqual(result["discarded"], 1)
        self.assertEqual(scan_engine.get_pending_incomplete(), [])

    def test_insert_ready_report_duplicate_returns_duplicates(self):
        # تأیید کاربر روی گزارشی که همزمان جای دیگری ثبت شده → رد تکراری، نه دوباره‌درج
        ok_row = make_row("1", "R1", "PASS", 0.5)
        report = make_report("dup_ready.txt", "PASS", "2025-12-07", "12:00:00", [ok_row])
        first = self.db.insert_ready_report(report, [ok_row])
        second = self.db.insert_ready_report(report, [ok_row])
        self.assertEqual(first["inserted"], 1)
        self.assertEqual(second["duplicates"], 1)
        self.assertEqual(second["inserted"], 0)

    def test_discard_invalid_index_raises(self):
        self._seed_pending()
        with self.assertRaises(ValueError):
            scan_engine.discard_pending_incomplete(index=9)
        self.assertEqual(len(scan_engine.get_pending_incomplete()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
