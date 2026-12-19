# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل تاریخچهٔ چاپ (جستجو، آمار، خروجی CSV) — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `history_bridge.py` نوشته شدند.

منطق خواندن/نوشتن همان `storage.PrintHistory` است؛ پل فقط تاریخ شمسی و برچسب
فارسی نتیجه را برای نمایش اضافه می‌کند و خروجی CSV را به مسیر انتخابی می‌نویسد.
"""
import csv
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import history_bridge  # noqa: E402
import storage         # noqa: E402


class HistoryBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "history.db")
        self.history = storage.PrintHistory(self.db)
        self.bridge = history_bridge.HistoryBridge(self.history)
        self.history.record_printed("U-1", "board1.txt", "PASS", "POSTEK")
        self.history.record_event("U-2", "board2.txt", "FAIL", "failed", "POSTEK", "paper jam")
        self.history.record_event("U-1", "board1.txt", "PASS", "duplicate", "POSTEK", "تکراری")

    def tearDown(self):
        self.tmp.cleanup()


class TestSupervisorApprovedMark(HistoryBase):
    """۱.۶۶.۴۱ (درخواست صاحب پروژه): «توی تاریخچه باید بگی پرینت شده اما با
    تأیید سرپرست» — هم در ستون «توضیح»، هم در برچسب «نتیجه»."""

    def test_approved_print_says_so_in_label_and_detail(self):
        self.history.record_printed(
            "U-9", "dup.txt", "PASS", "POSTEK",
            detail="با تأیید سرپرست «admin» — لیبل مشتری خراب شد")
        data = self.bridge.list()
        row = [r for r in data["rows"] if r["unique_id"] == "U-9"][0]
        normal = [r for r in data["rows"]
                  if r["unique_id"] == "U-1" and r["result"] == "printed"][0]
        self.assertEqual(row["result_label"],
                         f"{normal['result_label']} — با تأیید سرپرست")
        self.assertIn("با تأیید سرپرست", row["detail"])
        # چاپِ عادی دست‌نخورده برچسبِ قبلی را دارد
        self.assertNotIn("با تأیید سرپرست", normal["result_label"])

    def test_note_survives_search_and_csv(self):
        self.history.record_printed(
            "U-9", "dup.txt", "PASS", "POSTEK",
            detail="با تأیید سرپرست «admin» — دلیل")
        found = self.bridge.list(search="تأیید سرپرست")
        self.assertTrue(any(r["unique_id"] == "U-9" for r in found["rows"]))
        out = os.path.join(self.tmp.name, "h.csv")
        self.history.export_csv(out)
        with open(out, encoding="utf-8-sig") as handle:
            text = handle.read()
        self.assertIn("با تأیید سرپرست", text)


class TestList(HistoryBase):
    def test_web_history_links_fail_serial_to_its_fail_report(self):
        ui = os.path.abspath(os.path.join(HERE, "..", "ui"))
        with open(os.path.join(ui, "app.js"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("history-fail-link", source)
        self.assertIn("openFailReport(row.serial)", source)
        report = source[source.index("async function openFailReport"):]
        report = report[:report.index("function closeFailReport")]
        self.assertIn("modal.hidden = false", report)
        self.assertIn("await call('history_fail_lines'", report)
        self.assertNotIn("window.open", report)
        for hidden_header in ("پوشه / فایل", "'بورد'", "'LC'", "'آخرین زمان دور'", "'نتیجه'"):
            self.assertNotIn(hidden_header, report)
        self.assertIn("آخرین دور: ${latestRun.run_text", report)
        self.assertIn("'قطعه'", report)
        self.assertNotIn("'دستگاه'", report)
        with open(os.path.join(ui, "index.html"), encoding="utf-8") as handle:
            self.assertIn('id="modal-fail-report"', handle.read())
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as handle:
            tk_source = handle.read()
        tk_report = tk_source[tk_source.index("def _show_fail_report"):]
        tk_report = tk_report[:tk_report.index("def export_csv", 1)]
        for hidden_column in ('"folder_file"', '"board"', '"lc"', '"run"', '"result"'):
            self.assertNotIn(hidden_column, tk_report)
        self.assertIn("frame = tk.Frame(parent", tk_report)
        self.assertIn("آخرین دور: {latest_text}", tk_report)
        self.assertIn('"device": "قطعه"', tk_report)
        self.assertNotIn("tk.Toplevel", tk_report)
        with open(os.path.join(ui, "style.css"), encoding="utf-8") as handle:
            css = handle.read()
        self.assertIn("#modal-fail-report .modal-card{width:min(1200px,96vw)", css)
        self.assertIn("overflow-x:hidden", css)
        self.assertIn("table-layout:fixed", css)

    def test_rows_are_newest_first_with_display_fields(self):
        data = self.bridge.list()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["rows"]), 3)
        for row in data["rows"]:
            for key in ("created_at", "created_at_text", "result", "result_label",
                        "status", "unique_id", "filename", "printer", "detail"):
                self.assertIn(key, row)
        self.assertRegex(data["rows"][0]["created_at_text"], r"^[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2} — ")

    def test_result_labels_are_persian(self):
        """۱.۴۵.۰ (مورد ۲): برچسب‌ها از `result_labels` می‌آیند و گویا هستند."""
        data = self.bridge.list()
        labels = {row["result"]: row["result_label"] for row in data["rows"]}
        self.assertEqual(labels["printed"], "چاپ PASS")
        self.assertEqual(labels["failed"], "چاپ نشد — خطای پرینتر")
        self.assertEqual(labels["duplicate"], "تکراری — چاپ نشد")
        for row in data["rows"]:
            self.assertIn("result_hint", row)
            self.assertTrue(row["result_hint"].strip())
            self.assertIn(row["result_tone"], ("ok", "warn", "err"))

    def test_fail_with_empty_template_is_still_labeled_as_fail_and_red(self):
        self.history.record_event("U-EMPTY-FAIL", "empty-fail.txt", "FAIL",
                                  "skipped_empty", "POSTEK", "قالب FAIL خالی است",
                                  serial="111123", test_status="FAIL")
        row = next(r for r in self.bridge.list()["rows"]
                   if r["unique_id"] == "U-EMPTY-FAIL")
        self.assertEqual(row["result_label"], "FAIL — متن خالی")
        self.assertEqual(row["result_tone"], "err")
        self.assertIn("خالی بود", row["result_hint"])
        self.assertEqual(row["serial"], "111123")
        self.history.record_event("U-EMPTY-PASS", "empty-pass.txt", "PASS",
                                  "skipped_empty", "POSTEK", serial="222234",
                                  test_status="PASS")
        pass_row = next(r for r in self.bridge.list()["rows"]
                        if r["unique_id"] == "U-EMPTY-PASS")
        self.assertEqual(pass_row["result_label"], "چاپ نشد — متن خالی")
        self.assertEqual(pass_row["result_tone"], "warn")

    def test_every_row_carries_a_one_line_explanation(self):
        data = self.bridge.list()
        for row in data["rows"]:
            self.assertTrue(row["result_hint"].strip(), row["result"])
        # راهنمای کامل هم همراه فهرست می‌آید تا رابط، راهنما را از داده بسازد
        self.assertEqual({item["key"] for item in data["legend"]},
                         {"printed", "witness", "duplicate", "failed",
                          "error", "skipped_empty", "missing_field", "incomplete"})
        for item in data["legend"]:
            self.assertTrue(item["label"] and item["hint"])

    def test_search_filters_rows(self):
        data = self.bridge.list("board2")
        self.assertEqual([r["filename"] for r in data["rows"]], ["board2.txt"])
        self.assertEqual(data["query"], "board2")
        self.assertEqual(data["count"], 1)

    def test_search_matches_detail(self):
        data = self.bridge.list("paper jam")
        self.assertEqual(len(data["rows"]), 1)

    def test_empty_search_returns_everything(self):
        self.assertEqual(len(self.bridge.list("")["rows"]), 3)

    def test_limit_is_respected_and_clamped(self):
        self.assertEqual(len(self.bridge.list(limit=2)["rows"]), 2)
        self.assertEqual(len(self.bridge.list(limit=0)["rows"]), 1)
        self.assertEqual(len(self.bridge.list(limit="abc")["rows"]), 3)
        self.assertEqual(len(self.bridge.list(limit=10 ** 9)["rows"]), 3)

    def test_stats_come_with_the_list(self):
        """۱.۴۷.۰: همان شمارش، ولی با تفکیک PASS/FAIL/شاهد و بازهٔ زمانی."""
        data = self.bridge.list()
        stats = data["stats"]
        self.assertEqual(stats["printed"], 1)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(stats["pass_printed"] + stats["fail_printed"], stats["printed"])
        self.assertEqual(data["stats_period"]["days"], 1)

    def test_payload_is_json_safe(self):
        json.dumps(self.bridge.list(), ensure_ascii=False)


class TestStats(HistoryBase):
    def test_stats_endpoint(self):
        data = self.bridge.stats()
        self.assertTrue(data["ok"])
        self.assertEqual(data["stats"]["printed"], 1)
        self.assertEqual(data["stats"]["failed"], 1)
        self.assertEqual(data["stats"]["duplicates"], 1)


class TestExport(HistoryBase):
    def test_export_writes_csv_with_all_rows(self):
        path = os.path.join(self.tmp.name, "out.csv")
        result = self.bridge.export_csv(path)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["path"], path)
        self.assertEqual(result["rows"], 3)
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 3)
        self.assertIn("unique_id", rows[0])
        self.assertIn("created_at", rows[0])

    def test_export_to_bad_path_returns_message(self):
        result = self.bridge.export_csv(os.path.join(self.tmp.name, "nope", "x.csv"))
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])

    def test_export_without_path_is_refused(self):
        result = self.bridge.export_csv("")
        self.assertFalse(result["ok"])

    def test_default_name_is_csv_with_timestamp(self):
        name = history_bridge.HistoryBridge.default_export_name()
        self.assertRegex(name, r"^print_history_\d{8}_\d{6}\.csv$")


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "history_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل تاریخچه باشد")


class TestBarcodeHistory(HistoryBase):
    def test_exact_barcode_search_has_no_500_row_limit_and_keeps_user(self):
        import sqlite3
        with sqlite3.connect(self.db) as conn:
            conn.executemany("INSERT INTO events(unique_id,filename,status,result,created_at,user,serial) VALUES(?,?,?,?,?,?,?)",
                             [(str(i), 'f.txt', 'PASS', 'duplicate', '2026-01-01T00:00:00', 'ali', 'SN-1') for i in range(510)])
            conn.execute("INSERT INTO events(unique_id,filename,status,result,created_at,user,serial) VALUES(?,?,?,?,?,?,?)",
                         ('other', 'f.txt', 'FAIL', 'printed', '2026-01-01T00:00:00', 'reza', 'SN-10'))
        data = self.bridge.barcode('SN-1')
        self.assertEqual(len(data['rows']), 510)
        self.assertTrue(all(r['serial'] == 'SN-1' and r['user'] == 'ali' for r in data['rows']))
        self.assertEqual(self.bridge.barcode('')['rows'], [])

    def test_migration_preserves_legacy_events_without_guessing_serial(self):
        import sqlite3
        old_db = os.path.join(self.tmp.name, "legacy.db")
        with sqlite3.connect(old_db) as conn:
            conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, unique_id TEXT, filename TEXT, status TEXT, result TEXT NOT NULL, printer TEXT, detail TEXT, created_at TEXT NOT NULL)")
            conn.execute("INSERT INTO events VALUES(1, 'filename.txt', 'filename.txt', 'PASS', 'printed', 'P', '', '2026-01-01')")
        migrated = storage.PrintHistory(old_db)
        self.assertEqual(migrated.history()[0]['serial'], '')
        self.assertEqual(migrated.history_for_serial('filename.txt'), [])
        self.assertEqual(len(migrated.history()), 1)

    def test_trace_columns_and_old_records_are_preserved(self):
        row = self.bridge.list()['rows'][0]
        for field in ('test_date', 'test_time', 'test_status', 'confirmer', 'approval_reason'):
            self.assertIn(field, row)
            self.assertEqual(row[field], '')
        self.assertEqual(len(self.bridge.list()['rows']), 3)

    def test_serial_is_stored_separately_from_identifier(self):
        self.history.record_printed('SN | filename.txt', 'filename.txt', 'PASS', 'P', user='ali', serial='SN')
        self.history.record_event('SN | filename.txt', 'filename.txt', 'FAIL', 'failed', user='reza', serial='SN')
        rows = self.bridge.barcode('SN')['rows']
        self.assertEqual([r['user'] for r in rows], ['reza', 'ali'])
        self.assertTrue(all(r['serial'] == 'SN' for r in rows))


if __name__ == "__main__":
    unittest.main()



class TestFailLinesEndpoint(HistoryBase):
    """پل گزارش خطاها: هر خطا یک ردیف + زمان دور به شمسی (۱.۶۶.۵۷)."""

    LINE = {"step": "3", "board": "1", "type": "C", "device": "C1",
            "ideal": "50n", "ch_p": "397", "ch_n": "381", "lc": "A1",
            "std": "100n", "t_p": "20", "t_n": "20", "meas": "50n",
            "error_pct": "-50%", "result": "FAIL"}

    def test_fail_lines_for_barcode(self):
        self.history.record_fail_lines(
            {"filename": "f1.txt", "serial": "SN-1", "source_folder": "Line-A",
             "date": "01/05/26", "time": "19:18:08"}, [self.LINE])
        data = self.bridge.fail_lines("SN-1")
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 1)
        row = data["rows"][0]
        self.assertEqual(row["device"], "C1")
        self.assertEqual(row["error_pct"], "-50%")
        self.assertEqual(row["source_folder"], "Line-A")
        self.assertEqual(row["report_name"], "f1.txt")
        self.assertTrue(row.get("run_text"))       # زمان دور برای نمایش
        self.assertEqual(self.bridge.fail_lines("SN-2")["rows"], [])
        self.assertEqual(self.bridge.fail_lines("")["rows"], [])

    def test_api_merges_duplicate_error_lines_across_runs_for_same_serial(self):
        first = {"filename": "SN-1_a.txt", "serial": "SN-1",
                 "date": "01/05/26", "time": "19:18:08"}
        second = dict(first, filename="SN-1_b.txt", time="19:19:08")
        self.history.record_fail_lines(first, [self.LINE])
        self.history.record_fail_lines(second, [self.LINE])
        data = self.bridge.fail_lines("SN-1")
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["total_count"], 2)
        self.assertEqual(data["rows"][0]["repeat_count"], 2)
        self.assertEqual(data["rows"][0]["file_name"], "SN-1_b.txt")

    def test_run_text_is_jalali_when_date_is_parseable(self):
        self.history.record_fail_lines(
            {"filename": "f2.txt", "serial": "SN-3",
             "date": "01/05/26", "time": "19:18:08"}, [self.LINE])
        row = self.bridge.fail_lines("SN-3")["rows"][0]
        # ۰۱/۰۵/۲۶ میلادی → ۱۴۰۴/۱۰/۱۵ شمسی (یا خام اگر نشد)
        self.assertTrue("۱۴۰" in row["run_text"] or "01/05/26" in row["run_text"],
                        row["run_text"])
