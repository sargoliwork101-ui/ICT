# -*- coding: utf-8 -*-
"""راهنما با «مثال واضح» — نسخهٔ ۱.۶۶.۹۳.

درخواست صاحب پروژه: «راهنمارو با مثال واضح آپدیت کن».

قرارداد:
- هر بخش راهنما **دست‌کم یک مثال عینی** دارد (با عدد/متن مشخص، نه توضیح کلی).
- یک بخش کاملِ «مثال‌های کامل گام‌به‌گام» هست: از رسیدن گزارش تا لیبل، آفست،
  برش بارکد، شاهد، ضدتکرار، پشتیبان، سرور، خروجی و عیب‌یابی.
- مثال‌ها **درست** باشند: هر چه در مثال دربارهٔ دستورهای چاپ نوشته شده با خودِ
  موتور قالب (`templates_text`) سنجیده می‌شود، نه با ادعا.
- همان مثال‌ها در رابط وب هم روی صفحه هستند (راهنمای دو رابط یکی است).
"""
import io
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import guide_content  # noqa: E402
import templates_text  # noqa: E402

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def squeeze(text):
    return re.sub(r"\s+", " ", text)


def examples_of(section):
    return [item for item in section["items"] if "مثال" in item]


class TestEverySectionHasAnExample(unittest.TestCase):
    def test_no_section_is_left_without_an_example(self):
        naked = [s["id"] for s in guide_content.sections() if not examples_of(s)]
        self.assertEqual(naked, [], "این بخش‌ها مثال ندارند: %s" % naked)

    def test_examples_are_concrete_not_vague(self):
        """مثال باید عدد یا متن مشخص داشته باشد؛ «مثلاً» به‌تنهایی کافی نیست."""
        for section in guide_content.sections():
            for item in examples_of(section):
                has_digit = any(ch.isdigit() or ch in PERSIAN_DIGITS for ch in item)
                has_quote = "«" in item
                has_latin = re.search(r"[A-Za-z]{2,}", item) is not None   # مثل PASS، ABCDE، ali
                self.assertTrue(has_digit or has_quote or has_latin,
                                "%s: مثال بدون عدد/نقل‌قول/مقدار عینی است" % section["id"])
                self.assertGreater(len(item), 40, section["id"])

    def test_examples_avoid_ltr_arrow(self):
        for section in guide_content.sections():
            for item in examples_of(section):
                self.assertNotIn("\u2192", item, "قانون RTL: ← به‌جای →")


class TestWorkedExamplesSection(unittest.TestCase):
    def setUp(self):
        self.section = guide_content.section("examples")
        self.assertIsNotNone(self.section, "بخش «مثال‌های کامل گام‌به‌گام» نیست")
        self.items = self.section["items"]

    def test_it_is_the_last_section_and_rich(self):
        self.assertEqual(guide_content.ids()[-1], "examples")
        self.assertGreaterEqual(len(self.items), 12, "حداقل ۱۲ مثال گام‌به‌گام")

    def test_items_are_numbered_in_order(self):
        for index, item in enumerate(self.items, start=1):
            expected = "مثال %s" % str(index)
            persian = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"]
            number = "".join(persian[int(d)] for d in str(index)) if index > 9 else None
            self.assertIn("مثال", item)
            digit = item.split("مثال", 1)[1].strip().split("—")[0].strip()
            self.assertTrue(digit.isdigit() or any(ch in PERSIAN_DIGITS for ch in digit),
                            "شمارهٔ مثال پیدا نشد: %s" % item[:40])
            self.assertEqual(int("".join(str(PERSIAN_DIGITS.index(ch)) if ch in PERSIAN_DIGITS
                                          else ch for ch in digit if ch.isdigit() or ch in PERSIAN_DIGITS)),
                             index, "ترتیب مثال‌ها به‌هم خورده: %s" % item[:40])

    def test_it_covers_the_whole_workflow(self):
        joined = squeeze(" ".join(self.items))
        for word in ("اولین چاپ", "آفست", "برش بارکد", "QR", "شاهد", "ضدتکرار",
                     "پشتیبان", "سرور", "خروجی", "عیب‌یابی"):
            self.assertIn(word, joined, word)

    def test_real_feature_names_are_used(self):
        joined = squeeze(" ".join(self.items))
        for label in ("«چاپ شد»", "«تکراری»", "ناموفق — خطای پرینتر",
                      "بازگردانی از فایل پشتیبان", "انتقال داده‌ها به سرور", "تست اتصال"):
            self.assertIn(label, joined, label)


class TestExamplesAreTruthful(unittest.TestCase):
    """هر عدد/نتیجه‌ای که در مثال آمده با خودِ کد سنجیده می‌شود."""

    VALUES = {"barcode": "ABCDE12345", "serial": "ABC123", "date": "2026/12/13",
              "time": "15:12:30", "status": "PASS", "filename": "report_2512.txt"}

    def render(self, text):
        return templates_text.render_template(text, dict(self.VALUES))

    def test_barcode_slice_examples_are_correct(self):
        joined = squeeze(" ".join(guide_content.section("examples")["items"])
                         + " " + " ".join(guide_content.section("barcode")["items"]))
        for command, expected in (("{barcode,2,4}", "BCD"),
                                  ("{barcode,6,14}", "12345"),
                                  ("{barcode,3}", "CDE12345"),
                                  ("{barcode,2,10}", "BCDE12345")):
            self.assertIn(command, joined, command)
            self.assertEqual(self.render(command), expected, command)

    def test_serial_example_matches_the_report(self):
        self.assertEqual(self.render("SN: {serial}"), "SN: ABC123")
        self.assertIn("SN: ABC123", squeeze(" ".join(guide_content.section("examples")["items"])))

    def test_offset_direction_matches_the_code(self):
        """قرارداد کد: X مثبت = راست، Y مثبت = بالا (printing.py)."""
        source = read(os.path.join(CODE_DIR, "printing.py"))
        self.assertIn("Y مثبت = **بالا**", source)
        joined = squeeze(" ".join(guide_content.section("examples")["items"]))
        self.assertIn("Y مثبت = بالا", joined)
        self.assertIn("X مثبت = راست", joined)

    def test_csv_example_matches_the_exporter(self):
        """خروجی CSV همهٔ ردیف‌ها را می‌نویسد، پس فیلتر صفحه روی فایل اثر ندارد."""
        storage = read(os.path.join(CODE_DIR, "storage.py"))
        self.assertIn("rows = self.history(limit=10**9)", storage)
        joined = squeeze(" ".join(guide_content.section("examples")["items"])
                         + " " + " ".join(guide_content.section("history")["items"]))
        self.assertIn("همهٔ ردیف‌ها", joined)

    def test_backup_file_name_example_matches_the_generator(self):
        bridge = read(os.path.join(CODE_DIR, "history_bridge.py"))
        self.assertIn('print_history_', bridge)
        joined = squeeze(" ".join(guide_content.section("examples")["items"]))
        self.assertIn("print_history_20261219_103000.csv", joined)


class TestExamplesAreInBothInterfaces(unittest.TestCase):
    def setUp(self):
        self.html = read(os.path.join(UI_DIR, "index.html"))

    def test_the_new_tab_is_in_the_navigation(self):
        tabs = re.findall(r'class="guide-tab[^"]*" type="button" data-guide="([a-z_]+)"', self.html)
        self.assertEqual(tabs, guide_content.ids())
        self.assertEqual(tabs[-1], "examples")
        self.assertIn("۱۶.", self.html)

    def test_section_markup_and_items_are_on_the_page(self):
        start = self.html.index('id="guide-examples"')
        block = self.html[start:self.html.index("</section>", start)]
        section = guide_content.section("examples")
        self.assertIn(squeeze(section["title"]), squeeze(block))
        self.assertIn(squeeze(section["intro"]), squeeze(block))
        for item in section["items"]:
            self.assertIn(squeeze(item), squeeze(block))

    def test_section_counter_is_updated(self):
        self.assertIn("۱۶ بخش", self.html)
        self.assertNotIn("۱۵ بخش", self.html)

    def test_every_new_example_line_is_on_the_page(self):
        page = squeeze(self.html)
        for section in guide_content.sections():
            for item in examples_of(section):
                self.assertIn(squeeze(item), page, section["id"])

    def test_tk_guide_shows_examples_too(self):
        text = guide_content.full_text()
        self.assertIn("مثال‌های کامل گام‌به‌گام", text)
        self.assertIn("SN: ABC123", text)
        self.assertGreaterEqual(text.count("مثال"), 40)


if __name__ == "__main__":
    unittest.main(verbosity=2)
