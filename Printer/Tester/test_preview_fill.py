# -*- coding: utf-8 -*-
"""اندازهٔ صفحهٔ پیش‌نمایش «جایگاه چاپ» = ۷۰٪ فضای موجود — نسخهٔ ۱.۶۶.۹۷.

خواستهٔ صاحب پروژه (اسکرین‌شات پنجرهٔ «پیش‌نمایش و جایگاه چاپ»): «اندازهٔ این
پیش‌نمایش ۷۰ درصد تصویر باید باشه — قبلاً هم این موضوع رو درست کرده بودیم،
براش تستر بزار که تکرار نشه».

قرارداد این تست (با اجرای واقعی کد جاوااسکریپت، نه جست‌وجوی متن):
- ``PREVIEW_FILL`` دقیقاً ۰٫۷ است.
- مقیاس پیش‌نمایش = بهترین جا‌شدن × ۰٫۷ × بزرگ‌نمایی انتخاب‌شده.
- نتیجه هرگز از فضای موجود بیرون نمی‌زند و در بُعد محدودکننده دقیقاً ۷۰٪ است.
- بزرگ‌نمایی پیش‌نمایش (۵۰ تا ۲۰۰٪) درست اعمال می‌شود و مقدار نامعتبر یعنی ۱۰۰٪.
- خودِ پنجره هم از همین تابع استفاده می‌کند (تا دوباره مقدار دستی جای آن ننشیند).
"""
import io
import json
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


def read_app_js():
    return read_ui("app.js")


def extract(js, pattern):
    found = re.search(pattern, js)
    if found is None:
        raise AssertionError("در app.js پیدا نشد: " + pattern)
    return found.group()


def preview_code():
    js = read_app_js()
    return "\n".join([
        extract(js, r"function fitPreviewScale\([^)]*\) \{[\s\S]*?\n\}"),
        extract(js, r"const PREVIEW_FILL = [0-9.]+;"),
        extract(js, r"function previewScaleFor\([^)]*\) \{[\s\S]*?\n\}"),
        extract(js, r"function previewAreaSize\([^)]*\) \{[\s\S]*?\n\}"),
    ])


@unittest.skipUnless(shutil.which("node"), "node نصب نیست")
class TestPreviewIsSeventyPercent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = preview_code()
        cls.js = read_app_js()

    def run_node(self, body):
        script = "const assert = require('assert');\n" + self.code + "\n" + body
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr[-1200:])
        return result.stdout.strip()

    def test_fill_constant_is_seventy_percent(self):
        self.assertIn("const PREVIEW_FILL = 0.7;", self.code,
                      "عدد ۰٫۷ باید یک ثابتِ نام‌دار باشد، نه عدد جادویی")

    def test_scale_is_seventy_percent_of_the_best_fit(self):
        out = self.run_node(
            "console.log(previewScaleFor(80, 60, 600, 400, 100));")
        # بهترین جا‌شدن = min(600/80, 400/60) = 6.666… → ۷۰٪ آن
        self.assertAlmostEqual(float(out), min(600 / 80, 400 / 60) * 0.7, places=6)

    def test_page_is_seventy_percent_of_the_limiting_dimension(self):
        out = self.run_node("""
const scale = previewScaleFor(80, 60, 600, 400, 100);
console.log(JSON.stringify({w: 80 * scale, h: 60 * scale}));
""")
        size = json.loads(out)
        self.assertAlmostEqual(size["h"], 400 * 0.7, places=6)   # بُعد محدودکننده
        self.assertLessEqual(size["w"], 600)
        self.assertLessEqual(size["h"], 400)

    def test_never_overflows_the_area(self):
        for width, height in ((80, 60), (40, 100), (210, 297), (100, 100)):
            out = self.run_node(
                "const s = previewScaleFor(%d, %d, 520, 380, 100);"
                "console.log(JSON.stringify([%d * s, %d * s]));" % (width, height, width, height))
            w, h = json.loads(out)
            self.assertLessEqual(w, 520 + 1e-6)
            self.assertLessEqual(h, 380 + 1e-6)

    def test_preview_zoom_is_applied(self):
        out = self.run_node("""
const base = previewScaleFor(80, 60, 600, 400, 100);
console.log(JSON.stringify({
  half: previewScaleFor(80, 60, 600, 400, 50) / base,
  double: previewScaleFor(80, 60, 600, 400, 200) / base,
  bad: previewScaleFor(80, 60, 600, 400, "garbage") / base,
  tiny: previewScaleFor(80, 60, 600, 400, 10) / base
}));
""")
        ratios = json.loads(out)
        self.assertAlmostEqual(ratios["half"], 0.5, places=6)
        self.assertAlmostEqual(ratios["double"], 2.0, places=6)
        self.assertAlmostEqual(ratios["bad"], 1.0, places=6)
        self.assertAlmostEqual(ratios["tiny"], 1.0, places=6)   # بیرون از بازهٔ ۵۰–۲۰۰

    def test_modal_uses_the_shared_function(self):
        self.assertIn("previewScaleFor(data.canvas_w_mm, data.canvas_h_mm, area.width, area.height, PREVIEW_ZOOM)",
                      self.js, "پنجرهٔ جایگاه باید از همان تابع مشترک استفاده کند")
        self.assertNotIn("fitPreviewScale(data.canvas_w_mm, data.canvas_h_mm, availW, availH) * PREVIEW_ZOOM",
                         self.js, "مقیاس دستیِ قبلی نباید برگردد")

    def test_stage_size_is_written_from_the_scale(self):
        js = self.js
        start = js.index("const scale = previewScaleFor(")
        block = js[start:start + 400]
        self.assertIn("stage.style.width = width + 'px';", block)
        self.assertIn("stage.style.height = height + 'px';", block)


    # ---------- ۱.۶۶.۱۰۰: فضای پیش‌نمایش از خودِ کادر اندازه گرفته می‌شود ----------
    def test_available_height_is_measured_not_guessed(self):
        self.assertIn("previewAreaSize(holder)", self.js,
                      "ارتفاع فضای پیش‌نمایش باید از کادر واقعی خوانده شود")
        for magic in ("0.38", "Math.min(480", "window.innerHeight / stageRatio"):
            self.assertNotIn(magic, self.js,
                             "ضریب/سقف جادوییِ قبلی نباید برگردد: " + magic)

    def test_area_size_comes_from_the_box_rect(self):
        out = self.run_node("""
global.window = { innerHeight: 1080 };
const holder = {
  offsetWidth: 1344,
  clientWidth: 1344,
  getBoundingClientRect: () => ({ width: 1344, height: 520 })
};
console.log(JSON.stringify(previewAreaSize(holder)));
""")
        area = json.loads(out)
        self.assertEqual(area["width"], 1344 - 36)     # فقط حاشیهٔ داخلی ۱۸+۱۸
        self.assertEqual(area["height"], 520 - 36,    # دیگر سقف ۴۸۰ و ضریب ۰٫۳۸ نیست
                         "ارتفاع فضای پیش‌نمایش باید کل ارتفاع کادر باشد")

    def test_page_fills_seventy_percent_of_the_real_box(self):
        out = self.run_node("""
global.window = { innerHeight: 1080 };
const holder = {
  offsetWidth: 1344, clientWidth: 1344,
  getBoundingClientRect: () => ({ width: 1344, height: 620 })
};
const area = previewAreaSize(holder);
const s = previewScaleFor(100, 100, area.width, area.height, 100);
console.log(JSON.stringify({ page: 100 * s, area: area }));
""")
        data = json.loads(out)
        self.assertAlmostEqual(data["page"], data["area"]["height"] * 0.7, places=6,
                               msg="صفحه باید ۷۰٪ کادر واقعیِ پیش‌نمایش باشد")

    def test_modal_box_is_seventy_percent_of_the_window(self):
        css = re.sub(r"/\*.*?\*/", "", read_ui("style.css"), flags=re.S)
        rule = re.search(r"#modal-position \.pos-modal\{([^}]*)\}", css)
        self.assertIsNotNone(rule, "قاعدهٔ اندازهٔ پنجرهٔ پیش‌نمایش نیست")
        body = rule.group(1)
        self.assertIn("width:70vw", body, "عرض پنجرهٔ پیش‌نمایش باید ۷۰٪ پنجرهٔ برنامه باشد")
        self.assertIn("max-width:70vw", body,
                      "سقف عمومی ۵۶۰px باید صریحاً برداشته شود، وگرنه عرض می‌شکند")
        self.assertIn("height:92vh", body)
        canvas = re.search(r"\.pos-canvas\{([^}]*)\}", css)
        self.assertIsNotNone(canvas)
        self.assertIn("flex:1 1 auto", canvas.group(1), "کادر پیش‌نمایش باید کشسان باشد")
        self.assertNotIn("min-height:340px", canvas.group(1),
                         "min-height ثابت قبلی نباید برگردد")


if __name__ == "__main__":
    unittest.main(verbosity=2)
