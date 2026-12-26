# -*- coding: utf-8 -*-
"""قاعده‌های صفحهٔ تاریخچه — نسخهٔ ۱.۶۶.۸۵.

درخواست صاحب پروژه (اسکرین‌شات صفحهٔ تاریخچه):
۱) «نام فایل رو برداری و نشون ندی، اگر نیازه ذخیرش بکن».
۲) «توضیح رویداد هم خلاصه و کوچک باشه در حد ۵ کلمه و بقیه‌اش یا داخل تولتیپ
   نشون داده بشه یا وقتی که روش کلیک کردیم کامل در یک پنجرهٔ پاپ‌آپ».

قرارداد:
- ستون «فایل» در جدول تاریخچه نیست و هیچ‌جا در ردیف‌ها چاپ نمی‌شود.
- نام فایل **ذخیره** می‌ماند و همچنان در داده و خروجی CSV/جستجو هست.
- «توضیح رویداد» حداکثر ۵ کلمه در جدول، متن کامل در ``title`` (تولتیپ) و در
  پنجرهٔ ``modal-event-detail`` با کلیک.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import history_bridge  # noqa: E402
import storage         # noqa: E402


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


def history_header_cells(html):
    """خانه‌های سرستونِ جدول تاریخچه (همان جدولی که tbody آن hist-rows است)."""
    table = html[html.index('id="hist-rows"') - 2000:html.index('id="hist-rows"')]
    head = table[table.rindex("<thead>") + len("<thead>"):table.rindex("</thead>")]
    return re.findall(r"<th>(.*?)</th>", head)


class TestFileNameIsNotShown(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")
        self.js = read_ui("app.js")

    def test_history_table_has_no_file_column(self):
        cells = history_header_cells(self.html)
        self.assertIn("توضیح رویداد", cells)
        self.assertNotIn("فایل", cells, "ستون «فایل» نباید در جدول تاریخچه باشد")

    def test_rows_no_longer_render_the_filename(self):
        body = self.js[self.js.index("function renderHistory"):]
        body = body[:body.index("\nfunction ", 10)]
        self.assertNotIn("row.filename", body,
                         "ردیف‌های تاریخچه نباید نام فایل را نشان دهند")

    def test_file_name_is_still_stored_and_returned(self):
        tmp = tempfile.mkdtemp(prefix="ict_hist_ui_")
        try:
            history = storage.PrintHistory(os.path.join(tmp, "h.db"))
            history.record_printed("U-1", "board_name.txt", "PASS", "POSTEK")
            rows = history_bridge.HistoryBridge(history).list()["rows"]
            self.assertEqual(rows[0]["filename"], "board_name.txt",
                             "نام فایل باید ذخیره و در داده بماند (جستجو/CSV)")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestEventDetailIsShortWithPopup(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")
        self.js = read_ui("app.js")

    def test_summary_is_limited_to_five_words(self):
        self.assertIn("EVENT_DETAIL_WORDS = 5", self.js)
        self.assertIn("function shortText", self.js)
        self.assertIn("function eventDetailCell", self.js)

    def test_full_text_goes_to_tooltip_and_popup(self):
        self.assertIn("button.title = full", self.js)
        self.assertIn("function openEventDetail", self.js)
        self.assertIn('id="modal-event-detail"', self.html)
        self.assertIn('id="event-detail-text"', self.html)
        self.assertIn("btn-event-detail-close", self.js)

    def test_short_text_behaviour_with_node(self):
        """همان تابعِ واقعیِ رابط با node اجرا و سنجیده می‌شود (بدون مرورگر)."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node در این محیط نیست")
        source = self.js[self.js.index("function shortText"):]
        source = source[:source.index("\n}") + 2]
        script = (
            "const EVENT_DETAIL_WORDS = 5;\n" + source +
            "\nconst long = 'یک دو سه چهار پنج شش هفت';\n"
            "console.log(JSON.stringify([shortText(long), shortText('کوتاه است'),"
            " shortText(''), shortText(null)]));\n"
        )
        script_path = os.path.join(tempfile.mkdtemp(prefix="ict_short_"), "t.js")
        with open(script_path, "w", encoding="utf-8") as handle:
            handle.write(script)
        import subprocess
        out = subprocess.run([node, script_path], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        import json
        long_text, short, empty, none = json.loads(out.stdout)
        self.assertEqual(long_text, "یک دو سه چهار پنج…")
        self.assertEqual(short, "کوتاه است")
        self.assertEqual(empty, "")
        self.assertEqual(none, "")


class TestPrintStatusBadgeHasNoEmoji(unittest.TestCase):
    """۱.۶۶.۸۶ (درخواست صاحب پروژه): «اون دایره‌های قرمز و سبز … بردار از کنار
    نوشتهٔ چاپ شد و نشد» — برچسب فقط متن است، رنگش از کلاسِ خودش می‌آید."""

    def setUp(self):
        self.js = read_ui("app.js")

    def badge_code(self):
        """کدِ زندهٔ همین برچسب، بدون توضیحات (توضیح‌ها خودِ ایموجی را نام می‌برند)."""
        cell = self.js[self.js.index("const printCell = ()"):]
        cell = cell[:cell.index("return cell;")]
        cell = re.sub(r"/\*.*?\*/", "", cell, flags=re.S)
        return re.sub(r"//[^\n]*", "", cell)

    def test_badge_texts_are_plain_words(self):
        cell = self.badge_code()
        self.assertIn("'چاپ شد'", cell)
        self.assertIn("'چاپ نشد'", cell)
        for emoji in ("🟢", "🔴", "✅", "❌", "🟩", "🟥"):
            self.assertNotIn(emoji, cell, f"{emoji} نباید کنار متنِ وضعیت چاپ باشد")

    def test_badge_keeps_its_colour_class(self):
        cell = self.badge_code()
        self.assertIn("'print-status ' + (printed ? 'ok' : 'bad')", cell)


class TestHistoryTableStillWorks(unittest.TestCase):
    def test_every_rendered_cell_has_a_header(self):
        """تعداد خانه‌های هر ردیف باید با سرستون‌ها بخواند (ستونِ بی‌سر ستون نشود)."""
        html = read_ui("index.html")
        js = read_ui("app.js")
        cells = history_header_cells(html)
        body = js[js.index("function renderHistory"):]
        # ۱.۶۶.۱۴۰: ردیف‌ها حالا در تابعِ `buildRow` ساخته می‌شوند و با `return tr;`
        # برمی‌گردند (ساخت تدریجی)؛ مرز همان نقطه است، نه `frag.appendChild(tr)`.
        body = body[:body.index("return tr;")]
        appended = len(re.findall(r"tr\.appendChild\(", body))
        self.assertEqual(appended, len(cells),
                         f"سرستون‌ها {len(cells)} و خانه‌های ردیف {appended} — باید برابر باشند")


if __name__ == "__main__":
    unittest.main(verbosity=2)
