# -*- coding: utf-8 -*-
"""جای شمارهٔ نسخه: گوشهٔ بالا-راست خودِ برنامه، زیر متن‌های عنوان — نسخهٔ ۱.۶۶.۹۹.

خواستهٔ صاحب پروژه (دو اسکرین‌شات پشت سر هم): «ورژن نرم‌افزار رو از اون بالا بردار
بزار گوشهٔ سمت راست بالا زیر متن‌ها» و بعد از نسخهٔ ۱.۶۶.۹۸: «خوب چرا پس نیست؟».
درسِ گرفته‌شده: بَجِ نسخه فقط داخل صفحهٔ «تنظیمات» کافی نیست؛ باید در خودِ قاب
برنامه (نوار کناری، بالای صفحه) باشد تا همیشه دیده شود.

قرارداد این تست:
- ``#app-version`` آخرین فرزند ``.brand-text`` داخل ``.brand`` نوار کناری است.
- هیچ نسخه‌ای در صفحهٔ تنظیمات، کنار دکمه‌ها یا در صفحهٔ ورودِ جداگانه نمی‌ماند.
- مقدارش همان لحظهٔ ورود نوشته می‌شود (نه فقط با باز شدن تنظیمات) — با اجرای
  واقعی ``app.js`` در Node + jsdom بررسی می‌شود.
- بَج ظاهر بَج دارد (پس‌زمینه، قاب، گوشهٔ گرد) و متنش با «نسخه» شروع می‌شود.
"""
import io
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))

# اسکریپت Node: صفحه را واقعاً بالا می‌آورد، وارد می‌شود و جای بَج را برمی‌گرداند.
NODE_PROBE = r"""
const fs = require('fs');
const path = require('path');
const uiDir = process.env.ICT_UI_DIR;
const { JSDOM, VirtualConsole } = require('jsdom');
const css = fs.readFileSync(path.join(uiDir, 'style.css'), 'utf8');
const js = fs.readFileSync(path.join(uiDir, 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(uiDir, 'index.html'), 'utf8')
  .replace('<link rel="stylesheet" href="style.css">', '<style>' + css + '</style>')
  .replace('<script src="app.js"></script>', '<script>' + js + '</script>');
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', (e) => errors.push(String(e && e.message)));
const dom = new JSDOM(html, {
  url: 'http://localhost/index.html',
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  virtualConsole: vc,
});
const report = { before_login: null, after_login: null, errors };
setTimeout(() => {
  const doc = dom.window.document;
  const badge = doc.getElementById('app-version');
  const describe = () => {
    if (!badge) return { exists: false };
    const parent = badge.parentElement;
    const brand = parent && parent.closest('.brand');
    return {
      exists: true,
      text: badge.textContent.trim(),
      parent_class: parent ? parent.className : '',
      is_last_child: parent ? parent.lastElementChild === badge : false,
      inside_sidebar: !!brand && !!brand.closest('.sidebar'),
      hidden: !!badge.closest('[hidden]'),
      id_count: doc.querySelectorAll('#app-version').length,
      in_login: !!badge.closest('#login'),
      settings_has_version: doc.querySelectorAll('#view-settings .version-badge, #settings-version').length,
    };
  };
  report.before_login = describe();
  doc.getElementById('login-user').value = 'admin';
  doc.getElementById('login-pass').value = 'admin';
  const form = doc.getElementById('login-form');
  form.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }));
  setTimeout(() => {
    report.after_login = describe();
    process.stdout.write(JSON.stringify(report));
    process.exit(0);
  }, 900);
}, 900);
"""


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


@unittest.skipUnless(shutil.which("node"), "node نصب نیست")
class TestVersionBadgePlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read_ui("index.html")
        cls.css = re.sub(r"/\*.*?\*/", "", read_ui("style.css"), flags=re.S)
        cls.js = read_ui("app.js")
        cls.report = cls._run_probe()

    @classmethod
    def _run_probe(cls):
        # jsdom در پوشهٔ ui_tests نصب است؛ همان‌جا اجرا می‌کنیم تا require پیدا شود.
        work_dir = os.path.join(HERE, "ui_tests")
        check = subprocess.run(
            ["node", "-e", "require('jsdom')"],
            capture_output=True, text=True, cwd=work_dir)
        if check.returncode != 0:
            raise unittest.SkipTest("jsdom نصب نیست (npm install jsdom)")
        env = dict(os.environ, ICT_UI_DIR=UI_DIR)
        result = subprocess.run(
            ["node", "-e", NODE_PROBE],
            capture_output=True, text=True, timeout=180, cwd=work_dir, env=env)
        if result.returncode != 0:
            raise AssertionError("اجرای jsdom شکست خورد: " + result.stderr[-1500:])
        import json
        return json.loads(result.stdout)

    # ---------- جای بَج در صفحه ----------
    def test_badge_sits_under_the_brand_texts_in_the_sidebar(self):
        after = self.report["after_login"]
        self.assertTrue(after["exists"], "بَج نسخه در قاب برنامه نیست")
        self.assertTrue(after["inside_sidebar"],
                        "بَج باید در نوار کناری (قاب همیشگی برنامه) باشد")
        self.assertEqual(after["parent_class"], "brand-text",
                         "بَج باید داخل .brand-text باشد")
        self.assertTrue(after["is_last_child"],
                        "بَج باید آخرین فرزند متن‌ها باشد (زیر همهٔ متن‌ها)")

    def test_badge_is_not_in_the_login_screen_or_settings_page(self):
        after = self.report["after_login"]
        self.assertFalse(after["in_login"], "بَج نباید در صفحهٔ ورود باشد")
        self.assertEqual(after["settings_has_version"], 0,
                         "در صفحهٔ تنظیمات نباید بَج نسخه بماند")
        self.assertEqual(after["id_count"], 1, "شناسهٔ app-version باید یکتا باشد")

    # ---------- مقدار ----------
    def test_value_is_written_at_login_time(self):
        after = self.report["after_login"]
        self.assertRegex(after["text"], r"^نسخه\s+\S+",
                         "مقدار بَج باید همان لحظهٔ ورود نوشته شود")
        self.assertTrue(after["text"].replace("نسخه", "").strip(),
                        "بَج نباید خالی بماند")

    def test_value_does_not_depend_on_opening_settings(self):
        self.assertIn("function showApp(state) {", self.js)
        body = self.js[self.js.index("function showApp(state) {"):]
        body = body[:body.index("\n}")]
        self.assertIn("app-version", body,
                      "شمارهٔ نسخه باید در showApp نوشته شود، نه فقط applySettings")
        self.assertLess(body.index("app-version"), body.index("state.version"),
                        "مقدار باید از state.version همان ورود بیاید")

    def test_badge_visibility_does_not_wait_for_any_view(self):
        self.assertFalse(self.report["after_login"]["hidden"],
                         "بَج نباید داخل عنصر پنهان باشد")
        self.assertIn("unicode-bidi:plaintext", self.css,
                      "ترتیب «نسخه ۱.x» در RTL باید حفظ شود")

    # ---------- ظاهر ----------
    def test_badge_has_a_badge_look(self):
        rule = re.search(r"\.brand-text \.version-badge\{([^}]*)\}", self.css)
        self.assertIsNotNone(rule, "قاعدهٔ ظاهر بَج نسخهٔ نوار کناری نیست")
        body = rule.group(1)
        for part in ("margin-top", "padding", "font-size"):
            self.assertIn(part, body, part)
        shared = re.search(r"\.page-title \.version-badge,\.brand-text \.version-badge\{([^}]*)\}", self.css)
        self.assertIsNotNone(shared, "ظاهر مشترک بَج نیست")
        for part in ("border-radius", "border:1px solid"):
            self.assertIn(part, shared.group(1), part)

    def test_no_javascript_errors(self):
        self.assertEqual(self.report["errors"], [],
                         "خطای جاوااسکریپت: " + "; ".join(self.report["errors"])[:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
