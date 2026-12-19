# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

from app_core import build_context, process_report
from storage import PrintHistory
from templates_text import render_template


class FakePrinterModule:
    """جایگزین ماژول چاپ واقعی — ثبت فراخوانی‌ها به‌جای ارسال به پرینتر."""

    def __init__(self, fail_with=None):
        self.calls = []
        self.fail_with = fail_with

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append({"printer": printer_name, "text": text, "box": bool(box),
                           "offset_x_mm": offset_x_mm, "offset_y_mm": offset_y_mm,
                           "font_height_px": font_height_px,
                           "paper_width_mm": paper_width_mm,
                           "paper_height_mm": paper_height_mm})


class TestBuildContext(unittest.TestCase):
    """۱.۴۹.۰: {USER} = نام کاربری، {USER-CODE} = کد کاربر."""

    PARSED = {"serial": "S1", "date": "01/01/26", "time": "10:00:00",
              "status": "PASS", "filename": "f.txt", "unique_id": "U1"}

    def test_code_is_used_for_user(self):
        ctx = build_context(self.PARSED, user="1024", username="ali")
        self.assertEqual(ctx["user"], "ali")
        self.assertEqual(ctx["user-code"], "1024")
        self.assertEqual(ctx["username"], "ali")
        self.assertEqual(ctx["user_code"], "1024")

    def test_user_falls_back_to_username_when_code_empty(self):
        ctx = build_context(self.PARSED, user="", username="ali")
        self.assertEqual(ctx["user"], "ali")
        self.assertEqual(ctx["user-code"], "")
        self.assertEqual(ctx["user_code"], "")

    def test_render_end_to_end(self):
        ctx = build_context(self.PARSED, user="OP-7", username="ali")
        out = render_template("U={USER} C={USER-CODE}", ctx)
        self.assertEqual(out, "U=ali C=OP-7")


class TestWitnessAutoPrint(unittest.TestCase):
    """۱.۴۴.۰: «این برد نمونهٔ شاهد است» — از بارکد روی برد شناخته می‌شود.

    صاحب پروژه: «اگر این برد با این بارکد اومد بیاد و متن مربوط به اونو پرینت بگیره
    و تکراری بودن بارکد برای نمونه‌های شاهد مهم نیست. هر بار بیاد پرینت می‌گیره.»
    """

    def setUp(self):
        from witness_store import WitnessStore
        self.tmp = tempfile.mkdtemp(prefix="ict_core_witness_")
        self.history = PrintHistory(os.path.join(self.tmp, "test.db"))
        self.store = WitnessStore(os.path.join(self.tmp, "witness.db"))
        self.store.save({"code": "W-100", "title": "نمونهٔ مرجع",
                         "template": "شاهد {code} از {title}", "font_px": "22",
                         "part_barcode": "SN-2601-0042"})
        self.log = os.path.join(self.tmp, "witness_log.txt")
        shutil.copyfile(helpers.sample_path("witness_sample.txt"), self.log)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_once(self, fake, **kwargs):
        return process_report(self.log, self.history, "PRN", "PASS-TEXT", "FAIL-TEXT",
                              printer_module=fake, witness_store=self.store,
                              witness_default_font_px=34, **kwargs)

    def test_board_with_matching_barcode_prints_its_own_sheet(self):
        fake = FakePrinterModule()
        result, parsed = self.run_once(fake)
        self.assertEqual(result, "witness")
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(fake.calls[0]["text"], "شاهد W-100 از نمونهٔ مرجع")
        self.assertEqual(fake.calls[0]["font_height_px"], 22)     # فونت خودِ همان کد
        self.assertFalse(fake.calls[0]["box"])                    # بدون کادر، مثل FAIL
        self.assertEqual(parsed["witness_code"], "W-100")
        self.assertEqual(parsed["unique_id"], "SN-2601-0042")

    def test_witness_retains_original_test_information(self):
        result, parsed = self.run_once(FakePrinterModule(), username='ali')
        row = self.history.history()[0]
        self.assertEqual(result, 'witness')
        self.assertEqual((row['test_date'], row['test_time'], row['test_status']),
                         (parsed['date'], parsed['time'], 'PASS'))
        self.assertEqual(row['user'], 'ali')

    def test_spaced_barcode_in_table_cell_prints_correct_witness_every_time(self):
        barcode = "L20251210 15:12 67099 0263 H2"
        self.store.save({"code": "W-SPACED", "template": "MATCH {code}",
                         "part_barcode": barcode})
        with open(self.log, 'w', encoding='utf-8') as fh:
            fh.write("Serial Number: \nDate: 01/05/26\nTime: 08:00:00\nStatus: PASS\n"
                     "Step\tMeasured\tResult\n1\t" + barcode + "\tPASS\n")
        fake = FakePrinterModule()
        first, data = self.run_once(fake)
        second, _ = self.run_once(fake)
        self.assertEqual((first, second), ('witness', 'witness'))
        self.assertEqual(data['witness_code'], 'W-SPACED')
        self.assertEqual([call['text'] for call in fake.calls], ['MATCH W-SPACED'] * 2)

    def test_duplicate_barcode_prints_every_time(self):
        fake = FakePrinterModule()
        first, _ = self.run_once(fake)
        second, _ = self.run_once(fake)
        self.assertEqual((first, second), ("witness", "witness"))
        self.assertEqual(len(fake.calls), 2)
        self.assertFalse(self.history.is_printed("W-100"))       # ضدتکرار ثبت نمی‌شود

    def test_history_gets_a_witness_event_with_the_barcode(self):
        self.run_once(FakePrinterModule())
        rows = self.history.history(limit=10)
        self.assertEqual(rows[0]["result"], "witness")
        self.assertEqual(rows[0]["status"], "WITNESS")
        self.assertIn("SN-2601-0042", rows[0]["detail"])

    def test_witness_runs_before_dedup_and_before_status_checks(self):
        """فایل با وضعیت خراب هم اگر بارکدش بخواند، برگهٔ شاهد چاپ می‌شود."""
        broken = os.path.join(self.tmp, "broken.txt")
        with open(broken, "w", encoding="utf-8") as fh:
            fh.write("Serial Number: SN-2601-0042\r\nStatus: ???\r\n")
        fake = FakePrinterModule()
        result, _ = process_report(broken, self.history, "PRN", "P", "F",
                                   printer_module=fake, witness_store=self.store)
        self.assertEqual(result, "witness")
        self.assertEqual(len(fake.calls), 1)

    def test_unknown_barcode_falls_back_to_normal_printing(self):
        fake = FakePrinterModule()
        result, parsed = process_report(self.log, self.history, "PRN", "PASS-TEXT", "FAIL-TEXT",
                                        printer_module=fake, witness_store=None)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["text"], "PASS-TEXT")
        self.assertEqual(parsed["status"], "PASS")

    def test_printer_failure_is_reported_as_failed(self):
        fake = FakePrinterModule(fail_with="کاغذ تمام شد")
        result, _ = self.run_once(fake)
        self.assertEqual(result, "failed")
        rows = self.history.history(limit=10)
        self.assertEqual(rows[0]["result"], "failed")

    def test_witness_sheet_can_print_the_barcode_variable(self):
        self.store.save({"id": 1, "code": "W-100", "title": "نمونهٔ مرجع",
                         "template": "B={barcode}", "part_barcode": "SN-2601-0042"})
        fake = FakePrinterModule()
        self.run_once(fake)
        self.assertEqual(fake.calls[0]["text"], "B=SN-2601-0042")

    def test_unreadable_file_is_still_an_error(self):
        fake = FakePrinterModule()
        result, _ = process_report(os.path.join(self.tmp, "missing.txt"), self.history,
                                   "PRN", "P", "F", printer_module=fake,
                                   witness_store=self.store)
        self.assertEqual(result, "error")
        self.assertEqual(fake.calls, [])


class TestProcessReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_core_")
        self.db = os.path.join(self.tmp, "test.db")
        self.history = PrintHistory(self.db)
        self.src = helpers.sample_path("pass_sample.txt")
        self.src_fail = helpers.sample_path("fail_sample.txt")
        # کپی به پوشهٔ موقت تا از فایل نمونه دست نخورد
        self.pass_file = os.path.join(self.tmp, "Board 1_260105_072843.txt")
        self.fail_file = os.path.join(self.tmp, "Board 1_260105_191808.txt")
        shutil.copyfile(self.src, self.pass_file)
        shutil.copyfile(self.src_fail, self.fail_file)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_username_and_code_reach_template(self):
        fake = FakePrinterModule()
        result, _parsed = process_report(self.pass_file, self.history, "PRN",
                                         "U={USER} C={USER-CODE}", "x",
                                         printer_module=fake,
                                         user="1024", username="ali")
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["text"], "U=ali C=1024")

    def test_pass_prints_with_box_and_records(self):
        fake = FakePrinterModule()
        result, parsed = process_report(self.pass_file, self.history, "PRN",
                                        "PASS-TEXT {date}", "FAIL-TEXT {date}",
                                        printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(len(fake.calls), 1)
        self.assertTrue(fake.calls[0]["box"])
        self.assertEqual(fake.calls[0]["text"], "PASS-TEXT 01/05/26")
        self.assertTrue(self.history.is_printed("01/05/26 07:28:43"))

    def test_offsets_passed_through_to_print_module(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "P", "F", 2.5, -1.0, printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["offset_x_mm"], 2.5)
        self.assertEqual(fake.calls[0]["offset_y_mm"], -1.0)

    def test_dedup_parts_empty_prints_pass_every_time(self):
        fake = FakePrinterModule()
        r1, _ = process_report(self.pass_file, self.history, "PRN",
                               "P", "F", printer_module=fake, dedup_parts=[])
        r2, _ = process_report(self.pass_file, self.history, "PRN",
                               "P", "F", printer_module=fake, dedup_parts=[])
        self.assertEqual((r1, r2), ("printed", "printed"))

    def test_dedup_parts_datetime_ignores_serial(self):
        fake = FakePrinterModule()
        # همان فایل (سریال SN یکسان) با حالت datetime: اولین‌بار چاپ، بار دوم رد
        r1, _ = process_report(self.pass_file, self.history, "PRN",
                               "P", "F", printer_module=fake, dedup_parts=["date", "time"])
        r2, _ = process_report(self.pass_file, self.history, "PRN",
                               "P", "F", printer_module=fake, dedup_parts=["date", "time"])
        self.assertEqual(r1, "printed")
        self.assertEqual(r2, "duplicate")

    def test_fail_uses_separate_offset_profile(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.fail_file, self.history, "PRN",
                                   "P", "F", 2.0, 1.0, printer_module=fake,
                                   fail_offset_x_mm=-3.5, fail_offset_y_mm=4.5)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["offset_x_mm"], -3.5)
        self.assertEqual(fake.calls[0]["offset_y_mm"], 4.5)

    def test_pass_uses_separate_offset_profile(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "P", "F", 2.0, 1.0, printer_module=fake,
                                   pass_offset_x_mm=7.25, pass_offset_y_mm=-2.5)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["offset_x_mm"], 7.25)
        self.assertEqual(fake.calls[0]["offset_y_mm"], -2.5)

    def test_pass_without_profile_falls_back_to_generic(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "P", "F", 2.0, 1.0, printer_module=fake)
        self.assertEqual(fake.calls[0]["offset_x_mm"], 2.0)

    def test_font_size_passed_through(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "P", "F", 0.0, 0.0, 21, printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["font_height_px"], 21)

    def test_fail_prints_without_box(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.fail_file, self.history, "PRN",
                                   "PASS-TEXT {date}", "FAIL-TEXT {date}",
                                   printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertFalse(fake.calls[0]["box"])
        self.assertEqual(fake.calls[0]["text"], "FAIL-TEXT 01/05/26")

    def test_duplicate_not_printed_twice(self):
        fake = FakePrinterModule()
        r1, _ = process_report(self.pass_file, self.history, "PRN",
                               "X", "Y", printer_module=fake)
        r2, _ = process_report(self.pass_file, self.history, "PRN",
                               "X", "Y", printer_module=fake)
        self.assertEqual(r1, "printed")
        self.assertEqual(r2, "duplicate")
        self.assertEqual(len(fake.calls), 1)

    def test_failed_print_can_be_retried(self):
        fake = FakePrinterModule(fail_with="پرینتر خاموش است")
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "X", "Y", printer_module=fake)
        self.assertEqual(result, "failed")
        self.assertFalse(self.history.is_printed("01/05/26 07:28:43"))
        # تلاش دوباره پس از رفع خرابی
        fake.fail_with = None
        result2, _ = process_report(self.pass_file, self.history, "PRN",
                                    "X", "Y", printer_module=fake)
        self.assertEqual(result2, "printed")
        self.assertEqual(len(fake.calls), 1)

    def test_fail_prints_once_then_locked(self):
        """۱.۶۶.۷۸: FAIL هم مثل PASS «یک برگه = یک لیبل» است (قفل بعد از چاپ موفق)."""
        fake = FakePrinterModule()
        result, parsed = process_report(self.fail_file, self.history, "PRN",
                                        "PASS-TEXT {date}", "FAIL-TEXT {date}",
                                        printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(parsed["source_folder"], os.path.basename(self.tmp))
        self.assertEqual(len(fake.calls), 1)
        fail_lines = self.history.fail_lines_for_serial(parsed["serial"] or "")
        self.assertTrue(fail_lines)
        self.assertEqual(fail_lines[0]["source_folder"], os.path.basename(self.tmp))
        self.assertEqual(fail_lines[0]["report_name"], os.path.basename(self.fail_file))
        # FAIL چاپ‌شده قفل می‌شود؛ همان فایل دوباره چاپ نمی‌شود
        self.assertTrue(self.history.is_printed("01/05/26 19:18:08"))
        again, _ = process_report(self.fail_file, self.history, "PRN",
                                  "PASS-TEXT {date}", "FAIL-TEXT {date}",
                                  printer_module=fake)
        self.assertEqual(again, "duplicate")
        self.assertEqual(len(fake.calls), 1)

    def test_empty_pass_template_skips_and_not_marked_printed(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "   ", "FAIL-TEXT", printer_module=fake)
        self.assertEqual(result, "skipped_empty")
        self.assertEqual(fake.calls, [])
        self.assertFalse(self.history.is_printed("01/05/26 07:28:43"))
        # بعد از پر شدن متن، با پردازش دوباره چاپ می‌شود
        result2, _ = process_report(self.pass_file, self.history, "PRN",
                                    "PASS-TEXT {date}", "FAIL-TEXT", printer_module=fake)
        self.assertEqual(result2, "printed")

    def test_empty_fail_template_skips(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.fail_file, self.history, "PRN",
                                   "PASS-TEXT", "", printer_module=fake)
        self.assertEqual(result, "skipped_empty")
        self.assertEqual(fake.calls, [])
        # چاپ لازم نیست تا نتیجهٔ FAIL در تاریخچه ثبت شود.
        row = self.history.history()[0]
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["result"], "skipped_empty")

    def test_duplicate_pass_still_reports_after_empty_skip(self):
        # پرش اول: متن خالی ← رد چاپ؛ پرش دوم: تکرار PASS واقعی است، نه empty
        fake = FakePrinterModule()
        process_report(self.pass_file, self.history, "PRN", "", "F", printer_module=fake)
        process_report(self.pass_file, self.history, "PRN", "P", "F", printer_module=fake)
        result, _ = process_report(self.pass_file, self.history, "PRN", "P", "F", printer_module=fake)
        self.assertEqual(result, "duplicate")

    def test_broken_file_recorded_as_error(self):
        broken = os.path.join(self.tmp, "broken.txt")
        shutil.copyfile(helpers.sample_path("broken_sample.txt"), broken)
        fake = FakePrinterModule()
        result, _ = process_report(broken, self.history, "PRN", "X", "Y", printer_module=fake)
        self.assertEqual(result, "error")
        self.assertEqual(fake.calls, [])


class TestBarcodeEventIntegration(unittest.TestCase):
    def test_serial_and_operator_for_print_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = PrintHistory(os.path.join(tmp, "test.db"))
            path = os.path.join(tmp, "report.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Serial Number: SN-500\nDate: 01/05/26\nTime: 07:28:25\nStatus: PASS\n")
            for _ in range(2):
                process_report(path, history, "PRN", "PASS", "FAIL", username="ali",
                               printer_module=FakePrinterModule())
            rows = history.history()
            self.assertEqual([r["result"] for r in rows], ["duplicate", "printed"])
            self.assertEqual([r["serial"] for r in rows], ["SN-500", "SN-500"])
            self.assertEqual([r["user"] for r in rows], ["ali", "ali"])


    def test_trace_fields_for_normal_duplicate_approved_and_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = PrintHistory(os.path.join(tmp, "test.db"))
            path = os.path.join(tmp, "report.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Serial Number: SN-9\nDate: 01/05/26\nTime: 07:28:25\nStatus: PASS\nCONFIDENTIAL CONTENT\n")
            fake = FakePrinterModule()
            process_report(path, history, "PRN", "PASS", "FAIL", username="ali", printer_module=fake)
            process_report(path, history, "PRN", "PASS", "FAIL", username="ali", printer_module=fake)
            process_report(path, history, "PRN", "PASS", "FAIL", username="ali", printer_module=fake,
                           dup_auth={"confirmer": "boss", "reason": "damaged"})
            rows = history.history_for_serial('SN-9')
            self.assertEqual([r['result'] for r in rows], ['printed', 'duplicate', 'printed'])
            for row in rows:
                self.assertEqual((row['test_date'], row['test_time'], row['test_status']), ('01/05/26', '07:28:25', 'PASS'))
                self.assertEqual((row['user'], row['printer']), ('ali', 'PRN'))
                self.assertNotIn('CONFIDENTIAL CONTENT', str(row))
            self.assertEqual((rows[0]['confirmer'], rows[0]['approval_reason']), ('boss', 'damaged'))
            self.assertEqual(rows[1]['confirmer'], '')

    def test_failed_print_preserves_test_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = PrintHistory(os.path.join(tmp, "test.db"))
            path = os.path.join(tmp, "report.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Serial Number: SN-F\nDate: 01/05/26\nTime: 07:28:25\nStatus: FAIL\n")
            process_report(path, history, "PRN", "PASS", "FAIL", username="ali", printer_module=FakePrinterModule('offline'))
            row = history.history()[0]
            self.assertEqual((row['test_date'], row['test_time'], row['test_status'], row['result']), ('01/05/26', '07:28:25', 'FAIL', 'failed'))


class TestPanelFonts(unittest.TestCase):
    """فونت کادر PASS/FAIL باید در چاپ واقعی هم اعمال شود."""

    def setUp(self):
        import tempfile, shutil, helpers
        self._tmpmod = tempfile
        self.tmp = tempfile.mkdtemp(prefix="ict_font_")
        self.history = PrintHistory(os.path.join(self.tmp, "t.db"))
        self.pass_file = os.path.join(self.tmp, "Board 1_260105_072843.txt")
        self.fail_file = os.path.join(self.tmp, "Board 1_260105_191808.txt")
        shutil.copyfile(helpers.sample_path("pass_sample.txt"), self.pass_file)
        shutil.copyfile(helpers.sample_path("fail_sample.txt"), self.fail_file)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pass_panel_font_used(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.pass_file, self.history, "PRN",
                                   "P", "F", 0.0, 0.0, 34, "21", "15",
                                   printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["font_height_px"], 21)

    def test_fail_panel_font_used(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.fail_file, self.history, "PRN",
                                   "P", "F", 0.0, 0.0, 34, "21", "15",
                                   printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["font_height_px"], 15)

    def test_empty_panel_uses_global(self):
        fake = FakePrinterModule()
        result, _ = process_report(self.fail_file, self.history, "PRN",
                                   "P", "F", 0.0, 0.0, 40, "", "",
                                   printer_module=fake)
        self.assertEqual(result, "printed")
        self.assertEqual(fake.calls[0]["font_height_px"], 40)


if __name__ == "__main__":
    unittest.main()



class TestFailLinesSave(unittest.TestCase):
    """هر خطای هر بار تست موقع پردازش فایل ذخیره شود (۱.۶۶.۵۷)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_fail_")
        self.db = os.path.join(self.tmp, "test.db")
        self.history = PrintHistory(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_fail(self, serial="SN-77"):
        path = os.path.join(self.tmp, "SN-77_260105_191808.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"Serial Number: {serial}\n"
                     "Date: 01/05/26\nTime: 19:18:08\nStatus: FAIL\n"
                     "Step\tBoard\tType\tDevice\tIdeal\tCH+\tCH-\tLC\tSTD\tT+\tT-\tMeas\tError%\n"
                     "1\t1\tR\tRA1\t4.7K\t397\t391\tA1\t4.661K\t10\t10\t4.661K\t0%\n"
                     "3\t1\tC\tC1\t50n\t397\t381\tA1\t100n\t20\t20\t50n\t-50%\n")
        return path

    def test_fail_file_saves_each_error_line(self):
        path = self._write_fail()
        result, _parsed = process_report(path, self.history, "PRN", "P", "F",
                                         printer_module=FakePrinterModule())
        self.assertIn(result, ("printed", "duplicate", "skipped"))
        lines = self.history.fail_lines_for_serial("SN-77")
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["file_name"], "SN-77_260105_191808.txt")
        self.assertEqual(lines[0]["device"], "RA1")
        self.assertEqual(lines[1]["error_pct"], "-50%")
        # اتصال به تاریخچه: همان نام فایل در رویدادهای همان بارکد هست
        events = self.history.history_for_serial("SN-77")
        self.assertTrue(any(e.get("filename") == lines[0]["file_name"]
                            for e in events), events)

    def test_pass_file_saves_no_fail_lines(self):
        path = os.path.join(self.tmp, "p.txt")
        shutil.copyfile(helpers.sample_path("pass_sample.txt"), path)
        process_report(path, self.history, "PRN", "P", "F",
                       printer_module=FakePrinterModule())
        self.assertEqual(self.history.fail_lines_for_serial(""), [])
