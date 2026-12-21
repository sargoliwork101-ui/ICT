# -*- coding: utf-8 -*-
"""چیدمان پویا (داینامیک) رابط — نسخهٔ ۱.۶۶.۸۹.

درخواست صاحب پروژه: «برنامه باید ابعاد و اندازه و فونت‌هاش همه پویا باشن و
داینامیک — نباید وقتی صفحه رو کوچیک می‌کنیم بهم بریزه و توی هم فرو برن. در تمام
بخش‌ها باید این‌جوری باشه».

قرارداد:
- اندازه‌های اصلی (متن، تیتر، دکمه، ارتفاع کادرها، فاصله‌ها) با ``clamp()``
  از عرض پنجره پیروی می‌کنند، نه عددِ ثابت.
- در عرض‌های کوچک: نوار کناری باریک/ریل می‌شود، جدول‌ها افقی اسکرول می‌شوند،
  شبکه‌ها ستون‌کم می‌شوند و پنجره‌های بازشو داخل خودشان اسکرول دارند.
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


class TestFluidTokens(unittest.TestCase):
    def setUp(self):
        self.css = read_ui("style.css")

    def test_fluid_tokens_exist(self):
        for token in ("--fs-base:", "--fs-h1:", "--fs-btn:", "--pad-fluid:",
                      "--gap-fluid:", "--ctrl-h:"):
            self.assertIn(token, self.css, token)

    def test_tokens_use_clamp(self):
        block = self.css[self.css.index("--fs-base:"):]
        block = block[:block.index("}")]
        self.assertEqual(block.count("clamp("), 8, "همهٔ توکن‌ها پویا باشند")

    def test_body_and_titles_follow_the_tokens(self):
        self.assertIn("body{font-size:var(--fs-base)}", self.css)
        self.assertIn(".page-title h1{font-size:var(--fs-h1)}", self.css)
        self.assertIn(".muted{font-size:var(--fs-muted)}", self.css)
        self.assertIn(".btn{height:var(--ctrl-h)", self.css)

    def test_content_padding_is_fluid(self):
        self.assertIn(".content{padding:0 var(--pad-fluid)}", self.css)


class TestNothingOverlaps(unittest.TestCase):
    def setUp(self):
        self.css = read_ui("style.css")

    def test_boxes_may_shrink(self):
        block = self.css[self.css.index("/* هیچ فرزندی از کادرش بیرون نزند */"):]
        block = block[:block.index(".card-body{")]
        self.assertIn("min-width:0", block)

    def test_tables_scroll_instead_of_squeezing(self):
        self.assertIn(".table-wrap{overflow:auto;overscroll-behavior:contain}", self.css)
        self.assertIn(".table-wrap table{min-width:min(100%,640px)}", self.css)

    def test_modals_scroll_inside_themselves(self):
        self.assertIn("max-height:calc(100vh - 2 * clamp(8px,2vw,24px));overflow:auto",
                      self.css)

    def test_grids_use_auto_fit(self):
        self.assertIn("grid-template-columns:repeat(auto-fit,minmax(min(100%", self.css)
        self.assertIn(".stats,.stats-grid,.stat-row", self.css)

    def test_action_rows_wrap(self):
        self.assertIn(".page-actions,.form-actions,.row-inline,.card-head,.toolbar-actions"
                      "{flex-wrap:wrap}", self.css)


class TestBreakpoints(unittest.TestCase):
    def setUp(self):
        self.css = read_ui("style.css")

    def test_breakpoints_exist(self):
        for rule in ("@media (max-width:1180px)", "@media (max-width:980px)",
                     "@media (max-width:700px)", "@media (max-width:520px)",
                     "@media (max-height:700px)"):
            self.assertIn(rule, self.css, rule)

    def test_sidebar_becomes_a_rail_then_a_top_bar(self):
        rail = self.css[self.css.index("@media (max-width:980px)"):]
        rail = rail[:rail.index("@media (max-width:700px)")]
        self.assertIn(".app{grid-template-columns:76px minmax(0,1fr)}", rail)
        topbar = self.css[self.css.index("@media (max-width:700px)"):]
        topbar = topbar[:topbar.index("@media (max-width:520px)")]
        self.assertIn("grid-template-columns:1fr;grid-template-rows:auto minmax(0,1fr)",
                      topbar)
        self.assertIn("overflow-x:auto", topbar)

    def test_main_column_never_collapses(self):
        self.assertRegex(self.css, r"\.main\{[^}]*min-width:0")
        for layout in ("clamp(200px,18vw,228px) minmax(0,1fr)",
                       "76px minmax(0,1fr)",
                       "1fr;grid-template-rows:auto minmax(0,1fr)"):
            self.assertIn(layout, self.css,
                          "ستون اصلی همیشه minmax(0,1fr) باشد — " + layout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
