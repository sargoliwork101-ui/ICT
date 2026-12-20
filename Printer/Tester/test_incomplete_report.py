# -*- coding: utf-8 -*-
"""گزارشِ نیمه‌نوشته هیچ لیبلی چاپ نمی‌کند (۱.۶۶.۸۳).

خواستهٔ صاحب پروژه:
«برای فایل وقتی لیبل می‌گیری چرا باید دوباره هم بگیری؟ نمی‌فهمم — فایل تکست که
تغییری نکرده، زمانشم که از روی اون می‌خونی».

قرارداد:
- فایلِ کامل (آخرین خط تمام‌شده) **بی‌درنگ** چاپ می‌شود؛ هیچ مکثِ تازه‌ای اضافه نشده.
- فایلِ نیمه‌نوشته (آخرین خطِ ناتمام یا هنوز‌باز) ⇒ نتیجه ``incomplete``، هیچ چاپی،
  هیچ قفلی؛ دلیل فارسی در تاریخچه و پیام.
- اگر همان فایل بعداً کامل شد، یک بار (و فقط یک بار) چاپ می‌شود.
- اگر فایلِ ناقص دیگر هیچ‌وقت تغییر نکرد، پس از ``WATCH_INCOMPLETE_WAIT_SEC``
  همان یک‌بار چاپ می‌شود تا هیچ گزارشی بی‌چاپ نماند (fail-open).
"""
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers

import app_core
import auth
import main_bridge
import printing
import report_integrity
import result_labels
import storage
import watch_bridge
from storage import PrintHistory

TABLE = ("Step\tBoard\tType\tDevice\tIdeal\tCH+\tCH-\tLC\tSTD\tT+\tT-\t"
         "Meas\tError%\tResult")
ROW = "1\t1\tR\tRA1\t4.7K\t397\t391\tA1\t4.661K\t10\t10\t4.661K\t0%\t{result}"


def report_text(status="PASS", serial="SN-101", result="PASS"):
    return (f"Serial Number: {serial}\nDate: 02/05/26\nTime: 10:00:00\n"
            f"Status: {status}\n{TABLE}\n{ROW.format(result=result)}\n")


def half_text(text):
    """متن تا وسطِ اولین ردیف جدول — 「آخرین خط ناتمام」 قطعی."""
    return text[:text.index("RA1") + 3]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_incomplete_")
        self.history = PrintHistory(helpers.temp_db_path())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def process(self, path, printer, allow_incomplete=False):
        return app_core.process_report(path, self.history, "PRN", "PASS {serial}",
                                       "FAIL {serial}", printer_module=printer,
                                       dedup_parts=["serial"],
                                       allow_incomplete=allow_incomplete)


class TestIntegrityRule(unittest.TestCase):
    def test_unfinished_last_line_is_incomplete(self):
        text = report_text()
        self.assertEqual(report_integrity.incomplete_reason(text), "")
        self.assertEqual(report_integrity.incomplete_reason(text[:-5]),
                         report_integrity.REASON_UNFINISHED_LINE)

    def test_crlf_files_are_fine(self):
        self.assertEqual(report_integrity.incomplete_reason("a\r\nb\r\n"), "")

    def test_busy_file_is_incomplete(self):
        with mock.patch.object(report_integrity, "file_in_use", return_value=True):
            self.assertEqual(report_integrity.incomplete_reason("a\n", "x.txt"),
                             report_integrity.REASON_FILE_OPEN)

    def test_empty_text_is_not_judged_here(self):
        self.assertEqual(report_integrity.incomplete_reason(""), "")


class TestEngine(Base):
    def test_half_written_file_is_not_printed(self):
        text = report_text()
        path = self.write("half.txt", half_text(text))     # آخرین خط ناتمام
        fake = helpers.FakePrinter()
        result, parsed = self.process(path, fake)
        self.assertEqual(result, "incomplete")
        self.assertEqual(fake.calls, [])
        self.assertIn("کامل نوشته نشده", parsed.get("print_reason", ""))
        self.assertFalse(self.history.is_printed("SN-101"))
        self.assertEqual(self.history.history(limit=1)[0]["result"], "incomplete")

    def test_complete_file_prints_immediately(self):
        path = self.write("full.txt", report_text())
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_completed_file_prints_exactly_once(self):
        text = report_text()
        path = self.write("grow.txt", half_text(text))
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, fake)[0], "incomplete")
        self.write("grow.txt", text)                       # همان فایل کامل شد
        self.assertEqual(self.process(path, fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_fail_report_is_also_not_printed_while_half_written(self):
        text = report_text(status="FAIL", result="FAIL")
        path = self.write("fail_half.txt", text[:60])
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, fake)[0], "incomplete")
        self.assertEqual(fake.calls, [])

    def test_busy_file_waits_even_when_text_looks_complete(self):
        path = self.write("busy.txt", report_text())
        fake = helpers.FakePrinter()
        with mock.patch.object(report_integrity, "file_in_use", return_value=True):
            self.assertEqual(self.process(path, fake)[0], "incomplete")
        self.assertEqual(fake.calls, [])
        # فایل بسته شد ← بی‌درنگ چاپ
        self.assertEqual(self.process(path, fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_fail_open_prints_a_file_that_never_completes(self):
        text = report_text()
        path = self.write("never.txt", text[:70])
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, fake)[0], "incomplete")
        self.assertEqual(self.process(path, fake, allow_incomplete=True)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_stats_counts_incomplete(self):
        self.process(self.write("s.txt", report_text()[:50]), helpers.FakePrinter())
        stats = self.history.stats()
        self.assertEqual(stats["incomplete"], 1)
        self.assertEqual(stats["printed"], 0)


class TestLabels(unittest.TestCase):
    def test_label_hint_and_tone(self):
        key = result_labels.RESULT_INCOMPLETE
        self.assertEqual(key, app_core.RESULT_INCOMPLETE)
        self.assertIn(key, result_labels.KEYS)
        self.assertIn("فایل ناقص", result_labels.label(key))
        self.assertIn("کامل نوشته نشده", result_labels.hint(key))
        self.assertEqual(result_labels.tone(key), "warn")
        self.assertTrue(result_labels.label(key).strip())


class FakeWatcher:
    instances = []

    def __init__(self, folder, on_ready=None, **_kw):
        self.folder, self.on_ready = folder, on_ready
        FakeWatcher.instances.append(self)

    def mark_existing(self):
        pass

    def start(self):
        pass

    def stop(self):
        pass


class TestWatchRetry(unittest.TestCase):
    """فایلِ ناقص هیچ چاپی نمی‌دهد؛ و اگر کامل نشد، تایمرِ fail-open یک‌بار چاپ می‌کند."""

    def setUp(self):
        FakeWatcher.instances.clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_incomplete_watch_")
        self.folder = os.path.join(self.tmp, "reports")
        os.makedirs(self.folder)
        db = helpers.temp_db_path()
        self.history = storage.PrintHistory(db)
        self.store = auth.UserStore(db)
        self.printer = helpers.FakePrinter()
        self.patches = [
            mock.patch.object(printing, "list_windows_printers", return_value=["POSTEK"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
        ]
        for item in self.patches:
            item.start()
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.main.folder = self.folder
        watch_bridge.set_watch_method(self.history, "inline")
        self.bridge = watch_bridge.WatchBridge(
            self.main, self.store, printer_module=self.printer,
            watcher_factory=lambda folder, on_ready=None, **_k: FakeWatcher(folder, on_ready))

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.bridge.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, text, name="board.txt"):
        path = os.path.join(self.folder, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_half_file_prints_nothing_and_schedules_a_retry(self):
        text = report_text()
        path = self.write(half_text(text))
        self.bridge._on_new_file(path)
        self.assertEqual(self.printer.calls, [])
        self.assertEqual(self.bridge.events(0)["events"][-1]["result"], "incomplete")
        self.assertEqual(self.bridge.pending_retries(), 1,
                         "برای فایل ناقص باید یک انتظار ثبت شود")

    def test_scheduler_prints_a_file_that_never_completes(self):
        """پس از WATCH_INCOMPLETE_WAIT_SEC همان یک‌بار چاپ می‌شود (fail-open)."""
        text = report_text()
        path = self.write(half_text(text))
        with mock.patch.object(watch_bridge.config, "WATCH_INCOMPLETE_WAIT_SEC", 0.05):
            self.bridge._on_new_file(path)
            self.assertEqual(self.printer.calls, [])
            deadline = time.time() + 5.0
            while time.time() < deadline:
                events = self.bridge.events(0)["events"]
                if self.printer.calls and events and events[-1]["result"] == "printed":
                    break
                time.sleep(0.02)
        self.assertEqual(len(self.printer.calls), 1, "فایلِ رهاشده باید یک‌بار چاپ شود")
        self.assertEqual(self.bridge.events(0)["events"][-1]["result"], "printed")

    def test_retry_does_nothing_when_the_file_changed(self):
        text = report_text()
        path = self.write(half_text(text))
        self.bridge._on_new_file(path)
        stale = watch_bridge.watch_queue_worker.signature_of(path)
        complete = self.write(text)                        # فایل کامل شد
        self.bridge._retry_incomplete(path, stale)         # امضای کهنه ← کاری نمی‌کند
        self.assertEqual(self.printer.calls, [], "چاپ با رویداد تازه انجام می‌شود، نه انتظار")
        self.bridge._on_new_file(complete)
        self.assertEqual(len(self.printer.calls), 1)

    def test_complete_file_prints_at_once_without_any_retry(self):
        path = self.write(report_text())
        self.bridge._on_new_file(path)
        self.assertEqual(len(self.printer.calls), 1)
        self.assertEqual(self.bridge.pending_retries(), 0)
        self.assertIsNone(self.bridge._retry_thread, "برای فایل کامل هیچ ترد/انتظاری لازم نیست")

    def test_many_incomplete_files_share_one_thread(self):
        """کارِ دائم: برای هر فایل ناقص یک ترد ساخته نمی‌شود — فقط یک زمان‌بند."""
        before = threading.active_count()
        with mock.patch.object(watch_bridge.config, "WATCH_INCOMPLETE_WAIT_SEC", 30.0):
            for i in range(25):
                self.bridge._on_new_file(self.write(half_text(report_text()),
                                                    name=f"h{i}.txt"))
        self.assertEqual(self.printer.calls, [])
        self.assertEqual(self.bridge.pending_retries(), 25)
        self.assertLessEqual(threading.active_count(), before + 2,
                             "بیش از یک ترد برای انتظارها ساخته نشود")

    def test_same_path_is_scheduled_once(self):
        path = self.write(half_text(report_text()))
        with mock.patch.object(watch_bridge.config, "WATCH_INCOMPLETE_WAIT_SEC", 30.0):
            self.bridge._on_new_file(path)
            self.bridge._on_new_file(path)
        self.assertEqual(self.bridge.pending_retries(), 1)

    def test_pending_list_is_capped(self):
        with mock.patch.object(watch_bridge.WatchBridge, "MAX_PENDING_INCOMPLETE", 5), \
                mock.patch.object(watch_bridge.config, "WATCH_INCOMPLETE_WAIT_SEC", 30.0):
            for i in range(9):
                self.bridge._on_new_file(self.write(half_text(report_text()),
                                                    name=f"c{i}.txt"))
        self.assertEqual(self.bridge.pending_retries(), 5, "حافظه بی‌پایان رشد نکند")

    def test_stop_cancels_pending_retries(self):
        with mock.patch.object(watch_bridge.config, "WATCH_INCOMPLETE_WAIT_SEC", 30.0):
            self.bridge._on_new_file(self.write(half_text(report_text())))
        self.assertEqual(self.bridge.pending_retries(), 1)
        self.bridge.stop()
        self.assertEqual(self.bridge.pending_retries(), 0)
        self.assertIsNone(self.bridge._retry_thread)


if __name__ == "__main__":
    unittest.main(verbosity=2)
