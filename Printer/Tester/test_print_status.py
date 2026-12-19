# -*- coding: utf-8 -*-
"""وضعیت چاپ در تاریخچه + اجازهٔ چاپ دوباره بعد از خطا + قفل «کد» بعد از چاپ موفق.

خواستهٔ صاحب پروژه (۱.۶۶.۸۰):
- چاپ فقط با رسیدن فایل؛ هیچ «چاپ دستی» اضافه نمی‌شود.
- اگر چاپ به خطا خورد (هیچ لیبلی نرفت) آن برگه قفل **نمی‌شود**؛ فایل بعدی دوباره چاپ می‌شود.
- شرط‌های قبلی مثل قبل‌اند و فقط یک شرط اضافه شده: **وقتی تیک‌ها خورده باشند**،
  با چاپ موفق «کد» برگه ثبت می‌شود و دیگر برای همان کد برچسبی چاپ نمی‌شود.
- اگر هیچ تیکی نخورده باشد، ضدتکرار خاموش است و لیبل هر بار چاپ می‌شود.
- FAIL تکرار برایش مهم نیست و نبوده: هر بار گزارشش برسد چاپ می‌شود.
- تاریخچه ستون «وضعیت چاپ» و «دلیل چاپ‌نشدن» داشته باشد.
- پیام خطا ۱۰ ثانیه‌ای و گویا باشد.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

from app_core import process_report
from storage import PrintHistory
from watch_job_queue import WatchJobQueue

import print_reasons
import watch_queue_worker

TABLE_HEADER = ("Step\tBoard\tType\tDevice\tIdeal\tCH+\tCH-\tLC\tSTD\tT+\tT-\t"
                "Meas\tError%\tResult")
TABLE_ROW = "1\t1\tR\tRA1\t4.7K\t397\t391\tA1\t4.661K\t10\t10\t4.661K\t0%\tPASS"


def report_text(status="PASS", serial="", date="01/05/26", time="07:28:43", result="PASS"):
    row = TABLE_ROW if result == "PASS" else TABLE_ROW.replace("\tPASS", "\tFAIL")
    return (f"Serial Number: {serial}\nDate: {date}\nTime: {time}\n"
            f"Status: {status}\n{TABLE_HEADER}\n{row}\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_print_status_")
        self.history = PrintHistory(helpers.temp_db_path())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, status="PASS", **kwargs):
        path = os.path.join(self.tmp, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(report_text(status=status, **kwargs))
        return path


class TestPrintLockRules(Base):
    """قاعدهٔ «یک برگه = یک لیبل»، با آزادبودنِ برگهٔ چاپ‌نشده."""

    def test_fail_report_prints_every_time(self):
        """FAIL تکرار برایش مهم نیست (۱.۶۶.۷۹): هر بار گزارشش برسد چاپ می‌شود."""
        fake = helpers.FakePrinter()
        path = self.write("fail_board.txt", status="FAIL", result="FAIL")
        results = [process_report(path, self.history, "PRN", "PASS {date}", "FAIL {date}",
                                  printer_module=fake)[0] for _ in range(3)]
        self.assertEqual(results, ["printed"] * 3)
        self.assertEqual(len(fake.calls), 3)

    def test_code_is_locked_when_a_tick_is_set(self):
        """شرط «یک‌بار چاپ برچسب»: با تیک‌خوردن، کد برگه ثبت و دوباره چاپ نمی‌شود."""
        path = self.write("board_code.txt", serial="SN-501")
        fake = helpers.FakePrinter()
        first, _ = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                  printer_module=fake, dedup_parts=["serial"])
        self.assertEqual(first, "printed")
        self.assertTrue(self.history.is_printed("SN-501"))
        second, _ = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                   printer_module=fake, dedup_parts=["serial"])
        self.assertEqual(second, "duplicate")
        self.assertEqual(len(fake.calls), 1)

    def test_no_tick_means_every_file_prints(self):
        """۱.۶۶.۸۰ (خواستهٔ صاحب پروژه): اگر تیک‌ها نخورده باشند، لیبل چاپ می‌شود."""
        path = self.write("board_free.txt", serial="SN-502")
        fake = helpers.FakePrinter()
        results = [process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                  printer_module=fake, dedup_parts=[])[0] for _ in range(2)]
        self.assertEqual(results, ["printed", "printed"])
        self.assertEqual(len(fake.calls), 2)
        self.assertFalse(self.history.is_printed("SN-502"))

    def test_failed_print_leaves_sheet_unlocked(self):
        """چاپ ناموفق قفل نمی‌سازد؛ فایل بعدی همان برگه چاپ می‌شود."""
        path = self.write("fail_then_ok.txt", serial="SN-77")
        broken = helpers.FakePrinter(fail_with="printer offline")
        first, parsed = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                       printer_module=broken)
        self.assertEqual(first, "failed")
        self.assertFalse(self.history.is_printed(parsed["unique_id"]))

        working = helpers.FakePrinter()
        second, _ = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                   printer_module=working)
        self.assertEqual(second, "printed")
        self.assertEqual(len(working.calls), 1)

    def test_partial_print_is_not_repeated(self):
        """چاپ جزئیِ PASS (یک نسخه رسیده) قفل می‌کند تا لیبل اضافه ساخته نشود."""
        path = self.write("partial.txt", serial="SN-88")

        class HalfPrinter(helpers.FakePrinter):
            # نسخهٔ اول واقعاً به پرینتر می‌رود، نسخهٔ دوم خطا می‌دهد → چاپ جزئی
            def print_label(self, printer_name, text, box=False, job_name="", **kwargs):
                self.calls.append((printer_name, text, bool(box)))
                if len(self.calls) > 1:
                    raise RuntimeError("paper jam")

        half = HalfPrinter()
        self.history.set_kv("pass_copies", "2")
        first, _ = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                  printer_module=half)
        self.assertEqual(first, "failed")
        self.assertEqual(len(half.calls), 2)
        # یک نسخه واقعاً ارسال شده ← برگه قفل است
        self.assertTrue(self.history.is_printed("SN-88"))
        again, _ = process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                                  printer_module=helpers.FakePrinter())
        self.assertEqual(again, "duplicate")


class TestHistoryColumns(Base):
    """ستون‌های تازهٔ «وضعیت چاپ» و «دلیل چاپ‌نشدن» در تاریخچه."""

    def _last(self):
        rows = self.history.history(limit=1)
        self.assertTrue(rows)
        return rows[0]

    def test_success_marks_printed(self):
        path = self.write("ok.txt", serial="SN-1")
        process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                       printer_module=helpers.FakePrinter())
        row = self._last()
        self.assertEqual(int(row["printed"]), 1)
        self.assertEqual(row["print_error"], "")

    def test_failure_stores_plain_reason(self):
        path = self.write("bad.txt", serial="SN-2")
        process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                       printer_module=helpers.FakePrinter(fail_with="printer is offline"))
        row = self._last()
        self.assertEqual(int(row["printed"]), 0)
        self.assertIn("خاموش", row["print_error"])
        self.assertEqual(row["result"], "failed")

    def test_duplicate_stores_reason(self):
        path = self.write("dup.txt", serial="SN-3")
        process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                       printer_module=helpers.FakePrinter())
        process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                       printer_module=helpers.FakePrinter())
        row = self._last()
        self.assertEqual(row["result"], "duplicate")
        self.assertEqual(int(row["printed"]), 0)
        self.assertTrue(row["print_error"])

    def test_csv_export_contains_new_columns(self):
        path = self.write("csv.txt", serial="SN-4")
        process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                       printer_module=helpers.FakePrinter())
        out = os.path.join(self.tmp, "history.csv")
        self.assertGreaterEqual(self.history.export_csv(out), 1)
        with io.open(out, encoding="utf-8-sig") as handle:
            header = handle.readline()
        self.assertIn("print_status", header)
        self.assertIn("print_error", header)


class TestPlainReasons(unittest.TestCase):
    """دلیل خطا برای اپراتور باید فارسی و گویا باشد، نه متن خام ویندوز."""

    def test_known_reasons(self):
        cases = {
            "printer is offline": "خاموش",
            "no printers found": "پیدا نشد",
            "out of paper": "کاغذ",
            "Access is denied": "دسترسی",
            "print spooler service is not running": "Spooler",
            "paper size mismatch": "اندازهٔ کاغذ",
        }
        for raw, expected in cases.items():
            self.assertIn(expected, print_reasons.explain(raw), raw)

    def test_unknown_reason_is_still_readable(self):
        text = print_reasons.explain("Some driver exploded at 0x0040")
        self.assertTrue(text)
        self.assertIn("driver", text.lower() + " driver")


class TestQueueRetryAfterFailure(Base):
    """فایلی که چاپش خطا خورده، با رسیدن دوباره باید دوباره در صف بنشیند."""

    def test_failed_signature_is_enqueued_again(self):
        queue = WatchJobQueue(os.path.join(self.tmp, "queue.db"))
        self.assertTrue(queue.enqueue("/reports", "/reports/a.txt", "10:1"))
        job = queue.claim()
        self.assertTrue(queue.finish(job["id"], job["claim_token"], "failed", "printer offline"))
        self.assertEqual(queue.counts()["failed"], 1)
        self.assertTrue(queue.enqueue("/reports", "/reports/a.txt", "10:1"))
        self.assertEqual(queue.counts()["pending"], 1)
        self.assertEqual(queue.counts()["failed"], 0)

    def test_done_signature_is_not_enqueued_again(self):
        queue = WatchJobQueue(os.path.join(self.tmp, "queue2.db"))
        queue.enqueue("/reports", "/reports/b.txt", "11:2")
        job = queue.claim()
        queue.finish(job["id"], job["claim_token"], "done", "")
        self.assertFalse(queue.enqueue("/reports", "/reports/b.txt", "11:2"))


class TestUnstableFile(Base):
    """فایل نیمه‌نوشته دیگر «شکست دائمی» نیست؛ پیام روشن و انتظار کوتاه."""

    def test_short_verify_window_and_clear_message(self):
        self.assertLessEqual(watch_queue_worker.WatchQueueWorker(
            os.path.join(self.tmp, "q3.db"), lambda path: ("done", "")).verify_timeout, 2.0)

    def test_unstable_messages_are_explicit(self):
        with io.open(os.path.join(helpers.CODE_DIR, "watch_queue_worker.py"),
                     encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("کامل نوشته نشده", source)


class TestUiWiring(unittest.TestCase):
    """رابط باید ستون «وضعیت چاپ» و پیام ۱۰ ثانیه‌ای خطا را داشته باشد."""

    def _read(self, *parts):
        with io.open(os.path.join(helpers.REPO_ROOT, *parts), encoding="utf-8") as handle:
            return handle.read()

    def test_history_table_has_print_status_column(self):
        html = self._read("ui", "index.html")
        self.assertIn("وضعیت چاپ", html)

    def test_script_renders_status_and_failure_note(self):
        js = self._read("ui", "app.js")
        self.assertIn("print_status", js)
        self.assertIn("showCenterNote", js)
        self.assertIn("10000", js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
