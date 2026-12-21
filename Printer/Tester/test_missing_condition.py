# -*- coding: utf-8 -*-
"""شرطِ تیک‌خوردهٔ خالی ⇒ هیچ لیبلی چاپ نشود (۱.۶۶.۸۲).

خواستهٔ صاحب پروژه:
«اگر الان شرط برنامه روی بارکد باشه اما بارکد نداشته باشه چی می‌شه؟ …
 اگر شرط روی هر چی باشه و خالی باشه نباید لیبل بده» — و برای PASS و FAIL هر دو.

قرارداد:
- اگر برای حساب شرطی تیک خورده باشد و مقدارِ آن شرط در گزارش خالی باشد ⇒
  نتیجه ``missing_field`` («چاپ نشد — بارکد خالی»)، هیچ چاپی انجام نمی‌شود،
  قفلی هم ساخته نمی‌شود و دلیل در تاریخچه/پیام می‌آید.
- اگر هیچ تیکی نخورده باشد، مثل قبل لیبل چاپ می‌شود (قانون ۱.۶۶.۸۰).
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers

import dedup
import result_labels
from app_core import process_report
from storage import PrintHistory

TABLE = ("Step\tBoard\tType\tDevice\tIdeal\tCH+\tCH-\tLC\tSTD\tT+\tT-\t"
         "Meas\tError%\tResult")
ROW = "1\t1\tR\tRA1\t4.7K\t397\t391\tA1\t4.661K\t10\t10\t4.661K\t0%\t{result}"


def report_text(status="PASS", serial="", result="PASS"):
    return (f"Serial Number: {serial}\nDate: 02/05/26\nTime: 10:00:00\n"
            f"Status: {status}\n{TABLE}\n{ROW.format(result=result)}\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_missing_")
        self.history = PrintHistory(helpers.temp_db_path())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, **kwargs):
        path = os.path.join(self.tmp, name)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(report_text(**kwargs))
        return path

    def process(self, path, parts, printer):
        return process_report(path, self.history, "PRN", "PASS {serial}", "FAIL {serial}",
                              printer_module=printer, dedup_parts=parts)


class TestEmptyConditionBlocksTheLabel(Base):
    def test_pass_without_barcode_is_not_printed(self):
        path = self.write("pass_blank.txt")
        fake = helpers.FakePrinter()
        result, parsed = self.process(path, ["serial"], fake)
        self.assertEqual(result, "missing_field")
        self.assertEqual(fake.calls, [])
        self.assertIn("سریال", parsed.get("print_reason", ""))
        # قفلی ساخته نشده: فایل بعدیِ دارای بارکد باید چاپ شود
        self.assertFalse(self.history.is_printed(""))

    def test_fail_without_barcode_is_not_printed(self):
        """خواستهٔ صاحب پروژه: برای PASS و FAIL هر دو."""
        path = self.write("fail_blank.txt", status="FAIL", result="FAIL")
        fake = helpers.FakePrinter()
        result, _ = self.process(path, ["serial"], fake)
        self.assertEqual(result, "missing_field")
        self.assertEqual(fake.calls, [])

    def test_later_file_with_barcode_prints(self):
        blank = self.write("a_blank.txt")
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(blank, ["serial"], fake)[0], "missing_field")
        with_serial = self.write("b_ok.txt", serial="SN-900")
        self.assertEqual(self.process(with_serial, ["serial"], fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_no_tick_still_prints(self):
        path = self.write("no_tick.txt")
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, [], fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_unticked_field_may_be_empty(self):
        """سریال خالی است ولی تیکِ سریال نخورده → لیبل چاپ می‌شود."""
        path = self.write("only_date.txt", serial="")
        fake = helpers.FakePrinter()
        self.assertEqual(self.process(path, ["date"], fake)[0], "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_history_records_the_reason(self):
        path = self.write("blank_reason.txt")
        self.process(path, ["serial"], helpers.FakePrinter())
        rows = self.history.history(limit=5)
        self.assertEqual(rows[0]["result"], "missing_field")
        self.assertIn("خالی", rows[0]["print_error"])
        self.assertEqual(int(rows[0]["printed"] or 0), 0)

    def test_stats_counts_the_new_result(self):
        path = self.write("blank_stats.txt")
        self.process(path, ["serial"], helpers.FakePrinter())
        stats = self.history.stats()
        self.assertEqual(stats["missing_field"], 1)
        self.assertEqual(stats["printed"], 0)


class TestDedupHelper(unittest.TestCase):
    def test_missing_parts_lists_only_ticked_empty_ones(self):
        parsed = {"serial": "", "date": "02/05/26", "time": "10:00:00", "filename": "a.txt"}
        self.assertEqual(dedup.missing_parts(parsed, ["serial", "date"]), ["serial"])
        self.assertEqual(dedup.missing_parts(parsed, ["date", "time"]), [])
        self.assertEqual(dedup.missing_parts(parsed, []), [])
        self.assertEqual(dedup.missing_parts(parsed, None), [])

    def test_short_names_are_persian(self):
        self.assertIn("سریال", dedup.SHORT["serial"])
        for key in ("serial", "date", "time", "filename"):
            self.assertTrue(dedup.SHORT[key].strip(), key)


class TestLabelsCoverTheNewResult(unittest.TestCase):
    def test_label_hint_and_tone(self):
        key = result_labels.RESULT_MISSING_FIELD
        self.assertIn(key, result_labels.KEYS)
        self.assertIn("چاپ نشد", result_labels.label(key))
        self.assertIn("بارکد", result_labels.label(key))
        self.assertTrue(result_labels.hint(key).strip())
        self.assertEqual(result_labels.tone(key), "warn")


if __name__ == "__main__":
    unittest.main(verbosity=2)
