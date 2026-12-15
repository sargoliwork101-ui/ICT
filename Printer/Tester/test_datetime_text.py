# -*- coding: utf-8 -*-
"""۱.۴۸.۰ — «تاریخ و ساعتِ متن‌ها دو حالت: فونت وزیرمتن + شمسی، یا مثل الان».

این فایل سه لایه را می‌آزماید:
  ۱) خودِ تبدیل (`datetime_text`) — خالص و بدون tkinter/پرینتر
  ۲) مسیر واقعی چاپ (`app_core.process_report`) — متنِ رسیده به پرینتر
  ۳) سیم‌کشی رابط‌ها (وب و Tk) — دکمه/رادیو، ذخیره در kv و خواندن دوباره
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

UI_DIR = os.path.join(helpers.REPO_ROOT, "ui")

import datetime_text
from app_core import process_report
from storage import PrintHistory


class TestDatetimeText(unittest.TestCase):
    """تبدیل خالص: میلادی گزارش ← شمسی و فارسی، یا دست‌نخوردنی."""

    def test_modes_and_defaults(self):
        self.assertEqual(datetime_text.MODES, ("as_is", "jalali"))
        self.assertEqual(datetime_text.DEFAULT, "as_is")
        self.assertEqual(datetime_text.normalize(None), "as_is")
        self.assertEqual(datetime_text.normalize(""), "as_is")
        self.assertEqual(datetime_text.normalize("shamsi"), "jalali")
        self.assertEqual(datetime_text.normalize("JALALI"), "jalali")
        self.assertEqual(datetime_text.normalize(True), "jalali")
        self.assertEqual(datetime_text.normalize("چیز نامعلوم"), "as_is")

    def test_labels_and_hints_are_persian(self):
        for mode in datetime_text.MODES:
            self.assertTrue(datetime_text.label(mode))
            self.assertTrue(datetime_text.hint(mode))
        self.assertIn("شمسی", datetime_text.label("jalali"))
        self.assertIn("Vazirmatn", datetime_text.label("jalali"))
        self.assertIn("01/05/26", datetime_text.hint("as_is"))

    def test_report_date_is_mm_dd_yy(self):
        moment = datetime_text.parse_report_date("01/05/26")
        self.assertIsNotNone(moment)
        self.assertEqual((moment.year, moment.month, moment.day), (2026, 1, 5))

    def test_jalali_date_and_time(self):
        self.assertEqual(datetime_text.jalali_date("01/05/26"), "۱۴۰۴/۱۰/۱۵")
        self.assertEqual(datetime_text.jalali_time("07:28:43"), "۰۷:۲۸:۴۳")

    def test_other_report_formats_are_understood(self):
        self.assertEqual(datetime_text.jalali_date("2026/01/05"), "۱۴۰۴/۱۰/۱۵")
        self.assertEqual(datetime_text.jalali_date("2026-01-05"), "۱۴۰۴/۱۰/۱۵")

    def test_unreadable_date_is_left_untouched(self):
        """لیبل نباید به‌خاطر یک تاریخ بد خالی یا «—» شود."""
        self.assertEqual(datetime_text.jalali_date("نامعلوم"), "نامعلوم")
        self.assertEqual(datetime_text.jalali_date(""), "")
        self.assertEqual(datetime_text.jalali_time(""), "")

    def test_convert_keeps_every_other_key(self):
        parsed = {"serial": "S1", "date": "01/05/26", "time": "07:28:43",
                  "status": "PASS", "unique_id": "U1"}
        out = datetime_text.convert(parsed, "jalali")
        self.assertEqual(out["date"], "۱۴۰۴/۱۰/۱۵")
        self.assertEqual(out["time"], "۰۷:۲۸:۴۳")
        self.assertEqual(out["serial"], "S1")
        self.assertEqual(out["unique_id"], "U1")
        self.assertEqual(parsed["date"], "01/05/26")      # ورودی دست‌نخورده

    def test_as_is_mode_changes_nothing(self):
        parsed = {"date": "01/05/26", "time": "07:28:43"}
        self.assertEqual(datetime_text.convert(parsed, "as_is"), parsed)
        self.assertEqual(datetime_text.convert(parsed, ""), parsed)

    def test_sample_text_for_preview(self):
        self.assertIn("۱۴۰۴/۱۰/۱۵", datetime_text.sample_text("jalali"))
        self.assertIn("01/05/26", datetime_text.sample_text("as_is"))


class FakePrinter:
    def __init__(self):
        self.calls = []

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        self.calls.append({"text": text, "box": box})


class TestPrintedLabel(unittest.TestCase):
    """مسیر واقعی: گزارش ← app_core ← متنی که به پرینتر می‌رود."""

    TEMPLATE = "QC {status}\nDate: {date}\nTime: {time}"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_datetime_")
        self.history = PrintHistory(os.path.join(self.tmp, "test.db"))
        self.log = os.path.join(self.tmp, "pass.txt")
        shutil.copyfile(helpers.sample_path("pass_sample.txt"), self.log)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _print(self, mode):
        fake = FakePrinter()
        result, _parsed = process_report(
            self.log, self.history, "PRN", self.TEMPLATE, self.TEMPLATE,
            printer_module=fake, datetime_mode=mode)
        self.assertEqual(result, "printed")
        return fake.calls[0]["text"]

    def test_as_is_mode_prints_the_report_values(self):
        text = self._print("as_is")
        self.assertIn("Date: 01/05/26", text)
        self.assertIn("Time: 07:28:43", text)

    def test_default_behaviour_is_unchanged(self):
        """بدون انتخاب صریح، همان چیزی که تا ۱.۴۷.۰ چاپ می‌شد چاپ می‌شود."""
        text = self._print(None)
        self.assertIn("Date: 01/05/26", text)

    def test_jalali_mode_prints_persian_date_and_time(self):
        text = self._print("jalali")
        self.assertIn("Date: ۱۴۰۴/۱۰/۱۵", text)
        self.assertIn("Time: ۰۷:۲۸:۴۳", text)
        self.assertNotIn("01/05/26", text)

    def test_dedup_identity_still_uses_the_report_values(self):
        """قاعدهٔ ضدتکرار نباید از تاریخِ شمسی ساخته شود (وگرنه نسخه‌های تکراری رد نمی‌شوند)."""
        self._print("jalali")            # اولین چاپ ثبت شد
        fake = FakePrinter()
        result, _ = process_report(
            self.log, self.history, "PRN", self.TEMPLATE, self.TEMPLATE,
            printer_module=fake, datetime_mode="jalali")
        self.assertEqual(result, "duplicate")
        self.assertEqual(fake.calls, [])


class TestBridgesAreWired(unittest.TestCase):
    """رابط‌ها و پل‌ها همان تابع را صدا می‌زنند — نه نسخهٔ جداگانه‌ای از تبدیل."""

    def _read(self, *parts):
        with open(os.path.join(helpers.CODE_DIR, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_main_bridge_exposes_the_mode(self):
        src = self._read("main_bridge.py")
        self.assertIn("import datetime_text", src)
        self.assertIn("def datetime_mode(self):", src)
        self.assertIn("def set_datetime_mode(self, mode):", src)
        self.assertIn('self.history.set_kv("datetime_mode", chosen)', src)
        self.assertIn('"datetime_mode": self.datetime_mode(),', src)
        self.assertIn('"datetime_labels": dict(datetime_text.LABELS),', src)

    def test_webview_api_exposes_it(self):
        src = self._read("desktop_api.py")
        self.assertIn("def set_datetime_mode(self, mode=None):", src)

    def test_watch_and_tk_pass_the_mode_to_the_core(self):
        watch = self._read("watch_bridge.py")
        self.assertIn("datetime_mode=main.datetime_mode(),", watch)
        app = self._read("printer_app.py")
        self.assertIn("import datetime_text", app)
        self.assertIn("self.var_datetime_mode", app)
        self.assertIn("datetime_mode=datetime_text.normalize(self.var_datetime_mode.get())", app)


class TestWebInterface(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(UI_DIR, "index.html"), encoding="utf-8") as fh:
            self.html = fh.read()
        with open(os.path.join(UI_DIR, "app.js"), encoding="utf-8") as fh:
            self.js = fh.read()
        with open(os.path.join(UI_DIR, "style.css"), encoding="utf-8") as fh:
            self.css = fh.read()

    def test_two_buttons_with_persian_labels(self):
        self.assertIn('id="dt-mode-seg"', self.html)
        self.assertIn('data-dt="as_is"', self.html)
        self.assertIn('data-dt="jalali"', self.html)
        self.assertIn("مثل حالا (میلادی)", self.html)
        self.assertIn("شمسی و فارسی (Vazirmatn)", self.html)
        self.assertIn('id="dt-mode-hint"', self.html)

    def test_click_saves_through_the_bridge(self):
        self.assertIn("async function setDatetimeMode(mode)", self.js)
        self.assertIn("call('set_datetime_mode', mode)", self.js)
        self.assertIn("function renderDatetimeMode()", self.js)
        self.assertIn("renderDatetimeMode();", self.js)     # در renderPrint صدا زده می‌شود
        self.assertIn("datetime_mode: data.datetime_mode || PRINT.datetime_mode,", self.js)
        self.assertIn("'#dt-mode-seg .seg-btn'", self.js)

    def test_demo_bridge_answers_too(self):
        """حالت نمایشی (بدون pywebview) هم باید دکمه‌ها را کار بیندازد."""
        self.assertIn("set_datetime_mode: (mode) => {", self.js)

    def test_styles_exist(self):
        for rule in (".dt-mode", "#dt-mode-seg .seg-btn.is-on", ".dt-mode-hint"):
            self.assertIn(rule, self.css)


class TestTkInterface(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            self.src = fh.read()

    def test_radio_buttons_are_dark_and_persian(self):
        at = self.src.index("tk.Radiobutton(row_dt")
        snippet = self.src[at:at + 600]
        self.assertIn("datetime_text.LABELS[mode]", snippet)
        self.assertIn("variable=self.var_datetime_mode", snippet)
        self.assertIn("bg=_BG", snippet)
        self.assertIn("selectcolor=_CARD", snippet)

    def test_choice_is_saved_and_reloaded(self):
        self.assertIn('self.history.set_kv("datetime_mode", chosen)', self.src)
        self.assertIn('self.history.get_kv("datetime_mode", "")', self.src)
        self.assertIn("def _on_datetime_mode(self, mode=None):", self.src)

    def test_tk_sample_print_follows_the_mode(self):
        at = self.src.index("def test_template_print(")
        body = self.src[at:at + 3000]
        self.assertIn("datetime_text.convert(", body)
        self.assertIn('self.var_datetime_mode.get()', body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
