# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «راهنمای کامل برنامه» — بخش‌بندی، محتوا و هم‌خوانی دو رابط
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول) — درخواست صاحب پروژه (۱.۴۵.۰، مورد ۴):

«یک راهنمای کامل داخل خود برنامه بگذار که همهٔ کارهایی که نرم‌افزار می‌کند را
با بخش‌بندی توضیح بدهد.»

قرارداد:
  ۱) راهنما در خود برنامه است (تب «راهنما» در رابط وب، دکمهٔ «📖 راهنما» در Tk)،
     نه فقط یک فایل HTML جدا.
  ۲) بخش‌بندی دارد و هر بخش عنوان، یک پاراگراف توضیح و چند بند کار دارد.
  ۳) همهٔ قابلیت‌های واقعی را پوشش می‌دهد (چاپ، فونت/سبک، جایگاه، برش بارکد،
     پایش، نتیجه‌ها، شاهد، تاریخچه، تنظیمات، کاربران، پشتیبان، لاگ، عیب‌یابی).
  ۴) متنش از یک منبع می‌آید (`Code/guide_content.py`) و نسخهٔ داخل `index.html`
     با آن یکی است — تست پایانی همین را می‌سنجد.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import app_core  # noqa: E402,F401  (برای اطمینان از سالم بودن ایمپورت‌ها)
import guide_content  # noqa: E402
import result_labels  # noqa: E402

# قابلیت‌هایی که راهنما باید پوشش بدهد
REQUIRED_IDS = ("start", "print", "style", "position", "barcode", "watch", "results",
                "witness", "history", "settings", "users", "backup", "logs",
                "troubleshooting", "shortcuts")


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def squeeze(text):
    return re.sub(r"\s+", " ", text)


class TestStructure(unittest.TestCase):
    def test_sections_are_complete(self):
        sections = guide_content.sections()
        self.assertGreaterEqual(len(sections), len(REQUIRED_IDS))
        self.assertEqual(guide_content.ids(), [s["id"] for s in sections])
        for section in sections:
            self.assertEqual(set(section), {"id", "title", "intro", "items"}, section["id"])
            self.assertRegex(section["id"], r"^[a-z_]+$")
            self.assertGreater(len(section["title"]), 3, section["id"])
            self.assertGreater(len(section["intro"]), 40, section["id"])
            self.assertGreaterEqual(len(section["items"]), 3, section["id"])
            for item in section["items"]:
                self.assertGreater(len(item), 15, section["id"])

    def test_ids_are_unique(self):
        self.assertEqual(len(set(guide_content.ids())), len(guide_content.ids()))

    def test_every_required_feature_has_a_section(self):
        missing = [key for key in REQUIRED_IDS if key not in guide_content.ids()]
        self.assertEqual(missing, [])

    def test_help_is_plain_persian_and_rtl(self):
        everything = squeeze(guide_content.full_text())
        self.assertNotIn("\u2192", everything)          # قانون RTL: ← به‌جای →
        for section in guide_content.sections():
            # عنوان‌ها فارسی‌اند، جز نام کادرها/اصطلاح‌های لاتین
            self.assertRegex(section["title"], r"[آ-ی]", section["id"])

    def test_lookup_helpers(self):
        self.assertEqual(guide_content.section("style")["id"], "style")
        self.assertIsNone(guide_content.section("nope"))
        self.assertGreater(guide_content.count_items(), 40)

    def test_plain_text_includes_the_title_and_every_item(self):
        for section in guide_content.sections():
            text = guide_content.plain_text(section["id"])
            self.assertIn(section["title"], text)
            for item in section["items"]:
                self.assertIn(item, text)
        self.assertEqual(guide_content.plain_text("nope"), "")


class TestContentCoversTheFeatures(unittest.TestCase):
    """راهنما نباید کلی باشد: باید دستورها و واژه‌های واقعی برنامه را داشته باشد."""

    def setUp(self):
        self.all_text = squeeze(guide_content.full_text())

    def test_print_commands_are_grouped_explained_and_examples_are_real(self):
        import templates_text
        items = guide_content.section('variables')['items']
        for token in ('{serial}', '{barcode}', '{date}', '{time}', '{status}', '{filename}',
                      '{id}', '{user}', '{username}', '{user-code}', '{user_code}',
                      '{date,short}', '{date,compact}', '{time,short}',
                      'QR{{serial}}', 'BARCODE{{serial}}', 'R{90}', '{barcode,2,4}'):
            matching = [item for item in items if token in item and 'مثال' in item]
            self.assertTrue(matching, token)
        self.assertEqual(templates_text.render_template('{barcode,2,4}', {'barcode':'ABCDE'}), 'BCD')
        self.assertEqual(templates_text.render_template('{serial:5}', {'serial':'ABCDE'}), '{serial:5}')
        self.assertTrue(any('{serial:5}' in item and 'پشتیبانی نمی' in item for item in items))
        html = read_ui('index.html')
        self.assertIn('aria-label="دستورهای چاپ"', html)
        with open(os.path.join(CODE_DIR, '..', 'GUIDE_POSTEK-C168-300S.html'), encoding='utf-8') as fh:
            manual = fh.read()
        self.assertIn('id="print-commands"', manual)
        for token in ('{date,compact}', 'QR{{serial}}', '{barcode,2,4}'):
            self.assertIn(token, manual)

    def test_text_style_is_explained(self):
        section = guide_content.section("style")
        joined = squeeze(" ".join(section["items"]))
        for word in ("ضخیم", "مورب", "زیرخط", "خط‌خورده", "پیش‌نمایش"):
            self.assertIn(word, joined)

    def test_barcode_slice_syntax_is_documented(self):
        section = guide_content.section("barcode")
        joined = " ".join(section["items"])
        self.assertIn("{barcode,2,10}", joined)
        self.assertIn("{barcode,29}", joined)

    def test_result_labels_come_from_the_single_source(self):
        section = guide_content.section("results")
        joined = " ".join(section["items"])
        for item in result_labels.legend():
            self.assertIn(item["label"], joined, item["key"])
            self.assertIn(squeeze(item["hint"]), squeeze(joined), item["key"])

    def test_failed_stats_card_is_explained(self):
        joined = squeeze(" ".join(guide_content.section("results")["items"]))
        self.assertIn("ناموفق", joined)
        self.assertIn("پرینتر خطا داد", joined)
        self.assertIn("وضعیت چاپ", joined)

    def test_server_and_fail_report_features_are_documented(self):
        """درخواست صاحب پروژه (۱.۶۶.۵۸): راهنما باید قابلیت‌های تازه را بگوید."""
        for word in ("«دیتابیس»", "تست اتصال", "بازگردانی", "قبل از بازنویسی",
                     "گزارش‌های خطاها", "آخرین دور", "before-switch",
                     "شش زیرتب"):
            self.assertIn(word, self.all_text, word)

    def test_main_features_are_named(self):
        for word in ("{user}", "چاپ فقط با رسیدن فایل", "بارکد قطعه", "ضدتکرار", "خروجی CSV",
                     "درایور پرینتر", "پشتیبان", "لاگ", "کلیدهای جهت‌دار"):
            self.assertIn(word, self.all_text, word)


class TestWebGuide(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")
        self.js = read_ui("app.js")
        self.css = read_ui("style.css")

    def test_guide_is_a_tab_inside_the_app(self):
        self.assertIn('data-view="guide"', self.html)
        self.assertIn("'guide'", self.js)
        self.assertRegex(self.html, r'id="view-guide"[^>]*hidden')
        self.assertIn('id="guide-tabs"', self.html)
        self.assertIn('id="guide-body"', self.html)

    def test_section_buttons_match_the_source(self):
        tabs = re.findall(r'class="guide-tab[^"]*" type="button" data-guide="([a-z_]+)"',
                          self.html)
        self.assertEqual(tabs, guide_content.ids())

    def test_every_title_intro_and_item_is_on_the_page(self):
        page = squeeze(self.html)
        for section in guide_content.sections():
            self.assertIn(squeeze(section["title"]), page, section["id"])
            self.assertIn(squeeze(section["intro"]), page, section["id"])
            for item in section["items"]:
                self.assertIn(squeeze(item), page, section["id"])

    def test_switching_sections_is_wired(self):
        self.assertIn("function showGuide(id)", self.js)
        self.assertIn("document.querySelectorAll('#guide-tabs .guide-tab')", self.js)
        self.assertIn("pane.hidden = pane.dataset.guide !== wanted;", self.js)

    def test_guide_is_styled(self):
        for rule in (".guide{", ".guide-nav{", ".guide-tab{", ".guide-tab.is-active{",
                     ".guide-section{", ".guide-list li{"):
            self.assertIn(rule, self.css, rule)


class TestTkGuide(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            self.source = fh.read()

    def test_hidden_tk_app_has_the_guide_button_and_window(self):
        self.assertIn("import guide_content", self.source)
        self.assertIn('self._banner_button(right, "📖 راهنما", self.open_guide)', self.source)
        self.assertIn("def open_guide(self, section_id=None):", self.source)
        self.assertIn("guide_content.plain_text(sec_id)", self.source)
        self.assertIn("guide_content.sections()", self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
