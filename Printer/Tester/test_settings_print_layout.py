# -*- coding: utf-8 -*-
"""چیدمان «تنظیمات ← چاپ و ابعاد» — نسخهٔ ۱.۶۶.۸۷.

درخواست صاحب پروژه (اسکرین‌شات همان صفحه):
«این صفحه رو مرتب و دسته‌بندی کن … ابعاد ورودی‌ها نباید یکیش کوچیک باشه یکیش
بزرگ باشه و … مثل یک برنامهٔ خوب».

قرارداد:
- صفحه به کارت‌های روشن دسته‌بندی شده: ابعاد، جابه‌جایی چاپ، اندازهٔ فونت، پایش
  خودکار و کارت آمار — هر بخش یک ``settings-group`` با عنوان.
- همهٔ ورودی‌های عددی یک اندازه‌اند: یا داخل ``unit-field`` (با واحد کنار عدد)
  یا ``.num`` یا داخل ``.stepper``؛ هیچ ورودیِ بی‌قاعده/بی‌اندازه نمانده است.
- همهٔ کادرها (عدد و انتخاب) ارتفاع ۴۰ پیکسل و چیدمان شبکه‌ای یکسان دارند.
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


class TestPrintSettingsPanel(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")
        self.css = read_ui("style.css")
        start = self.html.index('id="set-print"')
        end = self.html.index('id="set-text"')
        self.panel = self.html[start:end]

    def test_panel_is_split_into_named_groups(self):
        groups = re.findall(r'<section class="settings-group">', self.panel)
        self.assertEqual(len(groups), 4, "چهار دستهٔ روشن: ابعاد، جابه‌جایی، فونت، پایش")
        for title in ("ابعاد", "جابه‌جایی کلی چاپ", "اندازهٔ فونت چاپ",
                      "پایش خودکار و کارت آمار"):
            self.assertIn(title, self.panel, title)

    def test_every_field_sits_in_the_same_grid(self):
        self.assertIn('<div class="field-grid">', self.panel)
        fields = self.panel.count('class="field"')
        self.assertGreaterEqual(fields, 9, "همهٔ ورودی‌ها داخل field-grid هستند")

    def test_all_number_inputs_use_one_of_the_three_styles(self):
        for box in re.findall(r"<input[^>]*>", self.panel):
            self.assertTrue(
                any(mark in box for mark in ('class="num"', 'inputmode="decimal"')),
                box)
        # ورودی‌های اعشاری فقط داخل unit-field (واحد کنار عدد) هستند
        units = self.panel.count('class="unit-field"')
        self.assertEqual(units, 6, "عرض/ارتفاع لیبل، صفحهٔ سفید، X و Y")

    def test_all_ids_that_bridge_uses_still_exist(self):
        for element_id in ("set-paper-w", "set-paper-h", "set-canvas-w", "set-canvas-h",
                           "set-canvas-hint", "set-shift-x", "set-shift-y",
                           "set-watch-limit", "set-watch-method", "set-watch-recovery",
                           "set-stats-period", "set-font", "btn-font-minus",
                           "btn-font-plus", "stats-period-row", "watch-method-hint",
                           "stats-period-hint"):
            self.assertIn('id="%s"' % element_id, self.panel, element_id)

    def test_controls_share_one_height_and_width(self):
        self.assertIn(".unit-field{display:flex;align-items:center;height:40px", self.css)
        self.assertIn(".num{width:104px;height:40px", self.css)
        self.assertIn(".field-grid .select-wrap select{width:100%;height:40px}", self.css)
        self.assertIn("grid-template-columns:repeat(auto-fit", self.css)

    def test_no_leftover_old_rows(self):
        for old in ('class="dim-row"', 'class="font-row"', 'class="dim-title"'):
            self.assertNotIn(old, self.panel, old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
