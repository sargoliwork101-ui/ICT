# -*- coding: utf-8 -*-
"""دو دکمهٔ صفحهٔ «پشتیبان و بازگردانی» — هر کدام ۵۰٪ عرض — نسخهٔ ۱.۶۶.۹۱.

خواستهٔ صاحب پروژه (اسکرین‌شات): «این دوتا کلید رو ۵۰ درصد کن عرضشونو چرا انقدر
بردیشون تو هم».

قرارداد این تست‌ها:
- ردیفِ دو دکمه ``grid`` با دو ستونِ **برابر** (``repeat(2, minmax(0,1fr))``) است؛
  پس هیچ‌کدام پهن‌تر از دیگری نیست و «ساخت نسخهٔ پشتیبان» کل عرض را نمی‌خورد.
- هر دکمه ``width:100%`` و ``min-width:0`` دارد (تمامِ نیمهٔ خودش، بدون سرریز).
- بین دو دکمه فاصلهٔ روشن هست (≥۸ پیکسل) — به هم نمی‌چسبند.
- در پنجرهٔ خیلی باریک (≤۵۲۰) همان دو دکمه تمام‌عرض و زیر هم می‌شوند تا متن بریده نشود.
"""
import io
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


def css_without_comments():
    return re.sub(r"/\*.*?\*/", "", read_ui("style.css"), flags=re.S)


def rule_text(css, selector):
    """متنِ بدنهٔ آخرین قاعده‌ای که دقیقاً همین انتخابگر را دارد."""
    found = None
    for match in re.finditer(re.escape(selector) + r"\s*\{([^}]*)\}", css):
        found = match.group(1)
    return found


def strip_media(css):
    """همهٔ بلوک‌های ``@media`` را حذف می‌کند تا قاعده‌های پایه (بدون شرط عرض) بمانند."""
    out, index = [], 0
    while True:
        start = css.find("@media", index)
        if start < 0:
            out.append(css[index:])
            return "".join(out)
        out.append(css[index:start])
        depth, cursor = 0, css.find("{", start)
        while cursor < len(css):
            if css[cursor] == "{":
                depth += 1
            elif css[cursor] == "}":
                depth -= 1
                if depth == 0:
                    cursor += 1
                    break
            cursor += 1
        index = cursor


def media_block(css, query):
    start = css.find(query)
    if start < 0:
        return ""
    depth, index = 0, css.find("{", start)
    begin = index
    while index < len(css):
        if css[index] == "{":
            depth += 1
        elif css[index] == "}":
            depth -= 1
            if depth == 0:
                return css[begin:index + 1]
        index += 1
    return css[begin:]


class TestBackupButtonsAreHalfWidth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full_css = css_without_comments()          # شامل @media
        cls.css = strip_media(cls.full_css)            # فقط قاعده‌های پایه
        cls.row = rule_text(cls.css, "#set-backup .form-actions") or ""

    def test_row_is_a_two_equal_column_grid(self):
        self.assertIn("display:grid", self.row.replace(" ", ""),
                      "ردیف دکمه‌های پشتیبان باید شبکه‌ای باشد، نه flex با دکمهٔ کش‌آمده")
        self.assertIn("repeat(2,minmax(0,1fr))", self.row.replace(" ", ""),
                      "دو ستونِ برابر لازم است تا هر دکمه دقیقاً ۵۰٪ شود")

    def test_every_button_fills_its_own_half(self):
        rule = rule_text(self.css, "#set-backup .form-actions .btn") or ""
        compact = rule.replace(" ", "")
        self.assertIn("width:100%", compact)
        self.assertIn("min-width:0", compact, "بدون min-width:0 ممکن است دکمه از خانه سرریز کند")
        self.assertIn("justify-content:center", compact, "متن و آیکون هر دکمه وسطِ نیمهٔ خودش")

    def test_buttons_do_not_touch_each_other(self):
        gap = re.search(r"gap:(\d+)px", self.row)
        self.assertIsNotNone(gap, "فاصلهٔ بین دو دکمه تعریف نشده")
        self.assertGreaterEqual(int(gap.group(1)), 8, "دو دکمه نباید به هم بچسبند")

    def test_primary_is_no_longer_stretched_inside_this_row(self):
        # قاعدهٔ عمومی فقط برای ردیف‌های flex است؛ در این ردیف شبکه‌ای اثر ندارد.
        self.assertIn("display:grid", self.row.replace(" ", ""))
        self.assertNotIn("flex", self.row.replace(" ", ""),
                         "در ردیف شبکه‌ای نباید flex مانده باشد")

    def test_narrow_window_stacks_full_width(self):
        block = media_block(self.full_css, "@media (max-width:520px)")
        self.assertTrue(block, "نقطهٔ شکست باریک وجود دارد")
        self.assertIn("#set-backup .form-actions", block,
                      "در پنجرهٔ باریک باید تک‌ستونه شود تا متن دکمه بریده نشود")
        stacked = rule_text(block, "#set-backup .form-actions") or ""
        self.assertIn("grid-template-columns:minmax(0,1fr)", stacked.replace(" ", ""))


class TestBackupMarkup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        html = read_ui("index.html")
        start = html.find('id="set-backup"')
        end = html.find('id="view-logs"')
        assert start > 0 and end > start
        cls.section = html[start:end]
        row = re.search(r'<div class="form-actions">(.*?)</div>', cls.section, flags=re.S)
        cls.row = row.group(1) if row else ""

    def test_exactly_two_buttons_in_one_row(self):
        self.assertEqual(self.row.count("<button"), 2, "همان دو دکمه، نه کم نه زیاد")

    def test_ids_the_script_uses_are_unchanged(self):
        self.assertIn('id="btn-backup-create"', self.row)
        self.assertIn('id="btn-backup-restore"', self.row)

    def test_no_inline_widths(self):
        self.assertNotIn("style=", self.row, "عرض‌ها باید در CSS باشند نه inline")
        self.assertNotIn("width:", self.row)

    def test_both_buttons_share_the_same_size_rules(self):
        # هیچ‌کدام از دو دکمه قاعدهٔ عرض اختصاصی (id) ندارد؛ اندازه از کلاس می‌آید.
        css = css_without_comments()
        for selector in ("#btn-backup-create", "#btn-backup-restore"):
            self.assertIsNone(rule_text(css, selector),
                              f"{selector} نباید قاعدهٔ عرض جدا داشته باشد")


if __name__ == "__main__":
    unittest.main(verbosity=2)
