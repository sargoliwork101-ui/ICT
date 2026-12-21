# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست برچسب/توضیح نتیجه‌های چاپ — تاریخچه، پایش و کارت‌های آماری
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول) — درخواست صاحب پروژه (۱.۴۵.۰، مورد ۲ و ۳):

«توی تاریخچه، این «چاپ شاهد»، «چاپ‌شده»… یعنی چه؟ روشن‌ترش کن.»
««ناموفق» توی کارت آمار یعنی چه؟»

قرارداد:
  ۱) هر نتیجه یک **برچسب کوتاه** دارد که می‌گوید چاپ شد یا نشد
     («چاپ PASS» ← «چاپ برگهٔ شاهد» ← «تکراری — چاپ نشد» …).
  ۲) هر نتیجه یک **توضیح یک‌خطی** دارد (تولتیپ جدول و راهنمای زیر آن).
  ۳) «ناموفق» یعنی خطای پرینتر — نه فایل خراب؛ همین جمله در کارت آمار و راهنما هست.
  ۴) هر سه جا (تاریخچه، پایش، Tk) از یک منبع می‌خوانند؛ واژهٔ متناقض ممنوع.
  ۵) راهنمای داخل صفحه (`index.html`) با همین منبع یکی است — تست پایانی همین را
     می‌سنجد تا متن راهنما و کد از هم جدا نیفتند.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import app_core  # noqa: E402
import result_labels  # noqa: E402


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def squeeze(text):
    """فاصله/شکست خط‌های HTML را یکی می‌کند تا مقایسهٔ متن ساده ممکن شود."""
    return re.sub(r"\s+", " ", text)


class TestCatalog(unittest.TestCase):
    def test_keys_match_the_engine(self):
        self.assertEqual(result_labels.RESULT_PRINTED, app_core.RESULT_PRINTED)
        self.assertEqual(result_labels.RESULT_WITNESS, app_core.RESULT_WITNESS)
        self.assertEqual(result_labels.RESULT_DUPLICATE, app_core.RESULT_DUPLICATE)
        self.assertEqual(result_labels.RESULT_FAILED, app_core.RESULT_FAILED)
        self.assertEqual(result_labels.RESULT_ERROR, app_core.RESULT_ERROR)
        self.assertEqual(result_labels.RESULT_SKIPPED_EMPTY,
                         app_core.RESULT_SKIPPED_EMPTY)
        # ۱.۶۶.۸۲: نتیجهٔ تازهٔ «شرط تیک‌خورده در گزارش خالی است»
        self.assertEqual(result_labels.RESULT_MISSING_FIELD,
                         app_core.RESULT_MISSING_FIELD)
        # ۱.۶۶.۸۳: نتیجهٔ تازهٔ «گزارش هنوز کامل نوشته نشده است»
        self.assertEqual(result_labels.RESULT_INCOMPLETE, app_core.RESULT_INCOMPLETE)
        self.assertEqual(set(result_labels.KEYS),
                         {result_labels.RESULT_PRINTED, result_labels.RESULT_WITNESS,
                          result_labels.RESULT_DUPLICATE, result_labels.RESULT_FAILED,
                          result_labels.RESULT_ERROR, result_labels.RESULT_SKIPPED_EMPTY,
                          result_labels.RESULT_MISSING_FIELD, result_labels.RESULT_INCOMPLETE})

    def test_every_key_has_a_label_a_hint_and_a_tone(self):
        for key in result_labels.KEYS:
            label = result_labels.label(key)
            hint = result_labels.hint(key)
            self.assertTrue(label.strip(), key)
            self.assertTrue(hint.strip(), key)
            self.assertIn(result_labels.tone(key), ("ok", "warn", "err"), key)
            # برچسب‌ها فارسی‌اند، جز نام کادر (PASS)
            self.assertNotRegex(re.sub(r"PASS", "", label), r"[A-Za-z]", key)

    def test_labels_say_whether_it_printed(self):
        """هر برچسب باید روشن بگوید «چاپ شد» یا «چاپ نشد» — شکایت اصلی کاربر."""
        for key, label in result_labels.LABELS.items():
            self.assertRegex(label, r"چاپ", key)
            if key in (result_labels.RESULT_PRINTED, result_labels.RESULT_WITNESS):
                self.assertNotIn("نشد", label, key)
            else:
                self.assertIn("نشد", label, key)

    def test_witness_is_clearly_different_from_the_pass_label(self):
        self.assertNotEqual(result_labels.label("printed"),
                            result_labels.label("witness"))
        self.assertIn("شاهد", result_labels.label("witness"))
        self.assertNotIn("شاهد", result_labels.label("printed"))

    def test_unknown_result_falls_back_to_the_raw_key(self):
        self.assertEqual(result_labels.label("something_new"), "something_new")
        self.assertEqual(result_labels.hint("something_new"), "")
        self.assertEqual(result_labels.tone("something_new"), "")
        self.assertEqual(result_labels.label(None), "")
        self.assertEqual(result_labels.hint(none_result := None), "")
        self.assertEqual(none_result, None)

    def test_item_returns_the_whole_row_payload(self):
        item = result_labels.item("failed")
        self.assertEqual(set(item), {"key", "label", "hint", "tone"})
        self.assertEqual(item["label"], "چاپ نشد — خطای پرینتر")
        self.assertEqual(item["tone"], "err")

    def test_legend_follows_the_catalog_order(self):
        legend = result_labels.legend()
        self.assertEqual([item["key"] for item in legend], list(result_labels.KEYS))
        for item in legend:
            self.assertTrue(item["label"] and item["hint"])


class TestStats(unittest.TestCase):
    """مورد ۳: «ناموفق» چه چیزی را می‌شمارد؟"""

    def test_stats_info_splits_pass_fail_and_witness(self):
        """۱.۴۷.۰: «چند تاش PASS، چند تاش FAIL، چند تاش شاهد» — سه کارت جدا."""
        info = result_labels.stats_info({"pass_printed": 5, "fail_printed": 2,
                                         "witness": 3, "failed": 1, "duplicates": 4})
        self.assertEqual([card["key"] for card in info],
                         ["pass_printed", "fail_printed", "witness", "failed", "duplicates"])
        self.assertEqual([card["value"] for card in info], [5, 2, 3, 1, 4])

    def test_failed_card_explains_printer_error_and_retry(self):
        card = [c for c in result_labels.stats_info({}) if c["key"] == "failed"][0]
        self.assertIn("ناموفق", card["label"])
        self.assertIn("پرینتر", card["hint"])
        self.assertIn("وضعیت چاپ", card["hint"])

    def test_missing_or_broken_stats_are_zero(self):
        info = result_labels.stats_info(None)
        self.assertEqual([card["value"] for card in info], [0, 0, 0, 0, 0])
        info = result_labels.stats_info({"pass_printed": "x", "failed": None,
                                         "duplicates": "3"})
        self.assertEqual([card["value"] for card in info], [0, 0, 0, 0, 3])


class TestBridgesUseTheSameWords(unittest.TestCase):
    def test_history_and_watch_share_the_catalog(self):
        import history_bridge
        import watch_bridge
        self.assertEqual(history_bridge.RESULT_LABELS, result_labels.LABELS)
        self.assertEqual(watch_bridge.RESULT_LABELS, result_labels.LABELS)

    def test_tk_history_shows_the_persian_label_not_the_english_key(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("import result_labels", source)
        self.assertIn("result_labels.history_item(", source)
        self.assertIn("راهنمای نتیجه‌ها", source)
        self.assertIn("ناموفق (خطای پرینتر)", source)


class TestPageExplainsTheLabels(unittest.TestCase):
    """راهنمای داخل صفحه با منبع پایتون یکی است (نه یک لیست دستیِ جدا)."""

    def setUp(self):
        self.html = squeeze(read_ui("index.html"))

    def test_legend_block_is_removed_but_history_remains(self):
        self.assertNotIn('id="hist-legend"', self.html)
        self.assertNotIn('class="legend-row"', self.html)
        self.assertIn('id="hist-rows"', self.html)
        self.assertIn('id="hist-barcode"', self.html)

    def test_history_result_tooltip_is_preserved(self):
        js = read_ui("app.js")
        self.assertIn("if (row.result_hint) tag.title = row.result_hint", js)

    def test_failed_stat_card_is_explained_on_the_page(self):
        failed = [c for c in result_labels.stats_info({}) if c["key"] == "failed"][0]
        self.assertIn(squeeze(failed["hint"]), self.html)
        # کارت پایش + کارت تاریخچه (و در راهنمای داخل برنامه هم همین واژه آمده)
        self.assertGreaterEqual(self.html.count("ناموفق (خطای پرینتر)"), 2)

    def test_page_does_not_keep_the_old_ambiguous_words(self):
        """«چاپ‌شده»، «تکراری»، «ناموفق» دیگر برچسبِ نتیجه نیستند (برچسب کارت آمار بماند)."""
        patterns = [r'class="result-tag [a-z_ ]*">چاپ‌شده<',
                    r'class="result-tag [a-z_ ]*">تکراری<',
                    r'class="result-tag [a-z_ ]*">ناموفق<',
                    r'class="result-tag [a-z_ ]*">چاپ شاهد<']
        for pattern in patterns:
            self.assertIsNone(re.search(pattern, self.html), pattern)
        # ۱.۴۷.۰: کارت‌های آمار حالا «چاپ PASS / چاپ FAIL / برگهٔ شاهد» هستند
        self.assertIn('>چاپ PASS</span>', self.html)
        self.assertIn('>چاپ FAIL</span>', self.html)
        self.assertIn('>برگهٔ شاهد</span>', self.html)


class TestCss(unittest.TestCase):
    def test_removed_legend_has_no_obsolete_styles(self):
        css = read_ui("style.css")
        self.assertNotIn(".result-legend{", css)
        self.assertNotIn(".legend-row{", css)


if __name__ == "__main__":
    unittest.main(verbosity=2)
