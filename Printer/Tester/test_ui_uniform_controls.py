# -*- coding: utf-8 -*-
"""یکسان‌سازی اندازهٔ کنترل‌ها و ردیف دکمه‌ها در همهٔ صفحات — نسخهٔ ۱.۶۶.۹۲.

درخواست صاحب پروژه (اسکرین‌شات‌های دیتابیس و درایور): «این صفحه‌ها هم اندازه‌هاشو
درست کن و باتم‌هاشو مرتب کن و هم‌اندازه — دونه دونه نباید تمام صفحات رو بگم، خودت
بررسی کن و اصلاح کن».

قرارداد این تست‌ها (قابل سنجش، نه چشمی):
- همهٔ کنترل‌ها (دکمه، دکمهٔ کوچک، آیکون‌دکمه، تب، کادر، منو) از یک توکن ارتفاع
  (``--ctrl-h``) استفاده می‌کنند.
- هر ردیف با ۲ دکمهٔ متنی یا بیشتر «هم‌اندازه» است: ``grid`` با ستون‌های برابر.
- هیچ ردیف دکمه‌ای دکمهٔ کش‌آمده/لاغر ندارد (``flex:1 1 120px`` حاکم نیست).
- همهٔ فیلدهای صفحات تنظیمات داخل شبکهٔ ``.field-grid`` هستند (دیتابیس، ظاهر،
  چاپ و ابعاد، پشتیبان).
- درایور و دیتابیس هم پاورقیِ (خط جداکننده + راست‌چین) مثل بقیه دارند.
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


def css():
    return re.sub(r"/\*.*?\*/", "", read_ui("style.css"), flags=re.S)


class TestOneControlHeight(unittest.TestCase):
    def setUp(self):
        self.css = css()

    def test_buttons_use_the_shared_height(self):
        self.assertIn(".btn,.btn-sm{height:var(--ctrl-h)", self.css.replace("\n", ""),
                      "دکمهٔ معمولی و کوچک باید همان ارتفاع مشترک را داشته باشند")

    def test_icon_buttons_are_square(self):
        rules = re.findall(r"\.btn-icon,\.print-view \.btn-icon[^{]*\{([^}]*)\}", self.css)
        self.assertTrue(rules, "قاعدهٔ آیکون‌دکمهٔ مربعی نیست")
        body = rules[-1].replace(" ", "").replace("\n", "")   # آخرین قاعده حاکم است
        self.assertIn("width:var(--ctrl-h)", body)
        self.assertIn("height:var(--ctrl-h)", body)

    def test_inputs_and_selects_use_the_shared_height(self):
        compact = self.css.replace("\n", "").replace(" ", "")
        for selector in (".fieldinput", ".fieldselect", ".num", ".unit-field",
                         ".select-wrap", ".subtab"):
            self.assertIn(selector, compact.replace(",", ","), "کنترل جا افتاده: " + selector)
        self.assertIn(".fieldinput,.fieldselect,.field.inlineinput,.num,.unit-field,", compact)

    def test_no_tiny_or_giant_leftovers(self):
        # ارتفاع‌های پراکندهٔ قبلی باید با ارتفاع مشترک پوشانده شده باشند.
        compact = self.css.replace("\n", "").replace(" ", "")
        self.assertIn(".wit-sheet-title.btn-icon{width:var(--ctrl-h);height:var(--ctrl-h)", compact)

    def test_theme_zoom_box_really_is_a_grid(self):
        compact = self.css.replace("\n", "").replace(" ", "")
        self.assertIn(".display-zoom-controls.field-grid{display:grid;margin-top:16px}", compact,
                      "جعبهٔ بزرگ‌نمایی باید واقعاً شبکه شود، نه flex بماند")
        self.assertIn(".display-zoom-controls.field{max-width:none}", compact)

    def test_inline_number_field_is_fluid(self):
        compact = self.css.replace("\n", "").replace(" ", "")
        self.assertIn(".field.inlineinput{width:clamp(64px,6vw,88px)}", compact,
                      "کادر عددیِ کنارِ متن هم باید پویا باشد")


class TestEqualButtonRows(unittest.TestCase):
    def setUp(self):
        self.css = css().replace("\n", "").replace("  ", " ")

    def test_form_actions_split_the_row_equally(self):
        self.assertIn(".form-actions,.btn-equal{display:grid;grid-auto-flow:column;", self.css)
        self.assertIn("grid-auto-columns:minmax(0,1fr)", self.css)

    def test_every_button_fills_its_cell(self):
        self.assertIn(".form-actions>.btn,.btn-equal>.btn{width:100%;min-width:0;"
                      "justify-content:center}", self.css)

    def test_old_stretch_is_not_in_charge_anymore(self):
        # قاعدهٔ قدیمی در فایل هست، ولی ردیف‌ها دیگر flex نیستند؛ پس هیچ دکمه‌ای کش نمی‌آید.
        self.assertNotIn(".form-actions>.btn-primary{flex:1 1 120px}", self.css)

    def test_folder_modal_is_equal_too(self):
        self.assertIn("#modal-folder .form-actions{display:grid;grid-auto-flow:column;", self.css)

    def test_narrow_window_stacks_buttons(self):
        self.assertIn("grid-auto-flow:row;grid-template-columns:minmax(0,1fr)", self.css,
                      "در پنجرهٔ باریک دکمه‌ها باید زیر هم و تمام‌عرض شوند")


class TestThirdWidthRows(unittest.TestCase):
    """۱.۶۶.۹۴: سه دکمهٔ «درایور پرینتر» و «دیتابیس» هر کدام دقیقاً یک‌سومِ ردیف.

    درس گرفته‌شده: ردیفِ هم‌اندازه اگر داخل یک ظرفِ flex (مثل `.panel-foot`) باشد
    «به اندازهٔ محتوا» جمع می‌شود و ستون‌های 1fr به اندازهٔ متن هر دکمه درمی‌آیند —
    پس باید تمام‌عرض و با ستون‌های صریحِ برابر باشد.
    """

    @classmethod
    def setUpClass(cls):
        cls.css = css().replace("\n", "").replace("  ", " ")

    def test_driver_row_is_three_equal_columns(self):
        self.assertIn("#set-driver .panel-foot .row-inline{display:grid;"
                      "grid-template-columns:repeat(3,minmax(0,1fr));", self.css)
        self.assertIn("width:100%", self.css.split("#set-driver .panel-foot .row-inline{")[1][:200])

    def test_driver_footer_no_longer_shrinks_the_row(self):
        self.assertIn("#set-driver .panel-foot{display:block;", self.css,
                      "پاورقی flex باعث می‌شد ردیف جمع شود")

    def test_driver_buttons_fill_and_never_clip(self):
        rule = self.css.split("#set-driver .panel-foot .row-inline .btn{")[1].split("}")[0]
        for part in ("width:100%", "min-width:0", "white-space:normal", "min-height:var(--ctrl-h)"):
            self.assertIn(part, rule, part)

    def test_database_row_is_three_equal_columns(self):
        self.assertIn("#set-db .card-body > .row-inline{display:grid;"
                      "grid-template-columns:repeat(3,minmax(0,1fr));", self.css)

    def test_narrow_window_stacks_the_three_buttons(self):
        self.assertIn("@media (max-width:700px)", self.css)
        block = self.css.split("@media (max-width:700px)")[-1]
        self.assertIn("#set-driver .panel-foot .row-inline", block)
        self.assertIn("grid-template-columns:minmax(0,1fr)", block)


class TestMarkupUsesEqualRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read_ui("index.html")

    def section(self, start_marker, end_marker):
        start = self.html.index(start_marker)
        end = self.html.index(end_marker)
        return self.html[start:end]

    def test_database_actions_are_equal(self):
        db = self.section('id="set-db"', 'id="set-backup"')
        self.assertIn('class="row-inline btn-equal"', db)
        self.assertEqual(db.count("<button"), 3, "سه دکمهٔ دیتابیس باید بمانند")

    def test_driver_actions_are_equal(self):
        drv = self.section('id="set-driver"', 'id="set-db"')
        self.assertIn('class="row-inline btn-equal"', drv)
        self.assertEqual(drv.count("<button"), 4)   # ۳ دکمه + دکمهٔ تازه‌سازی

    def test_history_actions_are_equal(self):
        hist = self.section('id="view-history"', 'id="view-witness"')
        self.assertIn('<div class="btn-equal">', hist)
        self.assertIn('id="btn-hist-export"', hist)
        self.assertIn('id="btn-hist-clear"', hist)

    def test_database_fields_are_in_a_grid(self):
        db = self.section('id="set-db"', 'id="set-backup"')
        fields = db.count('class="field"')
        self.assertEqual(fields, 6, "شش فیلد دیتابیس باید بمانند")
        grid = db[db.index('<div class="field-grid">'):]
        self.assertGreaterEqual(grid.count('class="field"'), 6,
                                "همهٔ فیلدهای دیتابیس باید داخل شبکه باشند")

    def test_theme_zoom_fields_are_in_a_grid(self):
        theme = self.section('id="set-theme"', 'id="set-print"')
        self.assertIn('class="display-zoom-controls field-grid"', theme)


class TestEverySettingsPageIsBuiltTheSame(unittest.TestCase):
    """هر صفحهٔ تنظیمات: سرستون کارت + فیلدها در شبکه + ردیف عملیات هم‌اندازه."""

    def setUp(self):
        self.html = read_ui("index.html")

    def panel(self, name):
        start = self.html.index('id="%s"' % name)
        rest = self.html[start:]
        end = rest.find('<section class="card subpanel"', 5)
        return rest[:end] if end > 0 else rest

    def test_pages_have_a_field_grid_where_they_have_fields(self):
        for name in ("set-print", "set-backup", "set-db", "set-theme"):
            self.assertIn('field-grid', self.panel(name),
                          f"{name}: فیلدها باید در شبکهٔ یکسان باشند")

    def test_pages_with_several_buttons_have_an_equal_row(self):
        for name in ("set-db", "set-driver", "set-backup"):
            panel = self.panel(name)
            self.assertTrue('btn-equal' in panel or 'form-actions' in panel,
                            f"{name}: ردیف دکمه‌ها باید هم‌اندازه باشد")


if __name__ == "__main__":
    unittest.main(verbosity=2)
