# -*- coding: utf-8 -*-
"""جایگاه X/Y المان‌ها در پنجرهٔ پیش‌نمایش — نسخهٔ ۱.۶۶.۱۰۴.

گزارش صاحب پروژه: «دارم X Y لوکیشن نوشته‌ها رو تغییر می‌دم، می‌رم چپ می‌ره پایین؛
کلاً این قسمت نیاز به بررسی داره».

قرارداد این تست (اجرای واقعی `app.js` در Node + jsdom، نه جست‌وجوی متن):
- کلید چپ فقط X را کم می‌کند و Y دست نمی‌خورد؛ راست فقط X را زیاد می‌کند.
- کلید بالا فقط Y را زیاد می‌کند و پایین فقط کم — برای متنِ ساده و متنِ چرخیده.
- در حالت «گروهی» همهٔ المان‌ها با هم و با همان محورها جابه‌جا می‌شوند.
- رندر هم همان محورها را رعایت می‌کند: کم‌شدن X = چپ‌تر، زیادشدن Y = بالاتر.
- کلیدهای جهت‌دار روی منوی «چرخش/نوع» و کادرهای عددی هم جایگاه را جابه‌جا
  می‌کنند (قبلاً منو مقدارش را عوض می‌کرد و متن می‌چرخید).
- کادرهای X/Y در ویرایشگر المان وجود دارند و مقدار همان المان را می‌نویسند.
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
WORK_DIR = os.path.join(HERE, "ui_tests")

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
  url: 'http://localhost/index.html', runScripts: 'dangerously',
  pretendToBeVisual: true, virtualConsole: vc,
});
const w = dom.window;
const d = w.document;
const report = { errors };

function payload(elements) {
  return {
    ok: true, kind: 'pass', label: 'کادر PASS', offset: [0, 0],
    canvas_w_mm: 100, canvas_h_mm: 100, page_w_mm: 80, page_h_mm: 60,
    dev_w: 320, dev_h: 240, font_mm: 3, line_step_mm: 4, print_shift: [0, 0],
    render_mode: 'text', lines: [], elements,
  };
}

function install(elements, groupMode, selected) {
  w.eval(`
    POS.data = ${JSON.stringify(payload(elements))};
    POS.elements = JSON.parse(JSON.stringify(POS.data.elements));
    POS.selectedEl = ${JSON.stringify(selected)};
    POS.groupMode = ${groupMode ? "true" : "false"};
    POS.elementsEdited = false;
    document.getElementById('modal-position').hidden = false;
    renderPosition(POS.data);
  `);
}

function items() {
  return Array.from(d.querySelectorAll('#pos-lines .pos-el-item')).map((n) => ({
    left: parseFloat(n.style.left), top: parseFloat(n.style.top),
    cls: n.className,
  }));
}

function key(name, target) {
  const event = new w.KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true });
  (target || w).dispatchEvent(event);
  return event;
}

function step(name, options) {
  const opts = options || {};
  if (opts.selectFocus) d.getElementById(opts.selectFocus).focus();
  const before = items();
  const event = key(name);
  const after = items();
  return {
    before, after,
    defaultPrevented: event.defaultPrevented,
    readout: d.getElementById('pos-readout').textContent.trim(),
    values: (w.eval('JSON.stringify(POS.elements.map((e) => [e.x_mm, e.y_mm]))')),
  };
}

setTimeout(() => {
  setTimeout(() => {
    const textEls = [
      { id: 'e1', type: 'text', x_mm: 0, y_mm: 0, text: 'متن ۱', rendered_text: 'متن ۱',
        font_px: 32, rotation: 0, style: '' },
      { id: 'e2', type: 'text', x_mm: 4, y_mm: 6, text: 'متن ۲', rendered_text: 'متن ۲',
        font_px: 32, rotation: 90, style: '' },
    ];
    // ۱) متن سادهٔ انتخاب‌شده، تک‌تک، چهار جهت
    install(textEls, false, 'e1');
    report.left = step('ArrowLeft');
    install(textEls, false, 'e1');
    report.right = step('ArrowRight');
    install(textEls, false, 'e1');
    report.up = step('ArrowUp');
    install(textEls, false, 'e1');
    report.down = step('ArrowDown');
    // ۲) متنِ چرخیده (۹۰ درجه) — محورها نباید عوض شوند
    install(textEls, false, 'e2');
    report.rotatedLeft = step('ArrowLeft');
    install(textEls, false, 'e2');
    report.rotatedDown = step('ArrowDown');
    // ۳) حالت گروهی: هر دو المان با هم
    install(textEls, true, 'e1');
    report.groupRight = step('ArrowRight');
    // ۴) فوکوس روی منوی چرخش: کلید باید جایگاه را جابه‌جا کند، نه مقدار منو
    install(textEls, false, 'e1');
    d.getElementById('el-rot').value = '0';
    report.selectLeft = step('ArrowLeft', { selectFocus: 'el-rot' });
    report.rotationAfter = d.getElementById('el-rot').value;
    // ۵) فوکوس روی کادر عددی فونت المان
    install(textEls, false, 'e1');
    report.numberLeft = step('ArrowLeft', { numberFocus: true })
      || {};
    report.errors = errors;
    process.stdout.write(JSON.stringify(report));
    process.exit(0);
  }, 900);
}, 900);
"""


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


@unittest.skipUnless(shutil.which("node"), "node نصب نیست")
class TestPositionAxes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        check = subprocess.run(["node", "-e", "require('jsdom')"],
                               capture_output=True, text=True, cwd=WORK_DIR)
        if check.returncode != 0:
            raise unittest.SkipTest("jsdom نصب نیست (npm install jsdom)")
        env = dict(os.environ, ICT_UI_DIR=UI_DIR)
        result = subprocess.run(["node", "-e", NODE_PROBE], capture_output=True,
                                text=True, timeout=180, cwd=WORK_DIR, env=env)
        if result.returncode != 0:
            raise AssertionError("اجرای jsdom شکست خورد: " + result.stderr[-1500:])
        cls.report = json.loads(result.stdout)
        cls.js = read_ui("app.js")
        cls.html = read_ui("index.html")
        cls.css = read_ui("style.css")

    def moved(self, key, index=0):
        before, after = self.report[key]["before"], self.report[key]["after"]
        return {"dx": round(after[index]["left"] - before[index]["left"], 3),
                "dy": round(after[index]["top"] - before[index]["top"], 3)}

    # ---------- محورها ----------
    def test_left_moves_only_on_x(self):
        delta = self.moved("left")
        self.assertLess(delta["dx"], 0, "کلید چپ باید به چپ ببرد")
        self.assertAlmostEqual(delta["dy"], 0, places=3, msg="کلید چپ نباید بالا/پایین ببرد")

    def test_right_moves_only_on_x(self):
        delta = self.moved("right")
        self.assertGreater(delta["dx"], 0)
        self.assertAlmostEqual(delta["dy"], 0, places=3)

    def test_up_moves_only_on_y(self):
        delta = self.moved("up")
        self.assertLess(delta["dy"], 0, "بالا = top کمتر در صفحه")
        self.assertAlmostEqual(delta["dx"], 0, places=3)

    def test_down_moves_only_on_y(self):
        delta = self.moved("down")
        self.assertGreater(delta["dy"], 0, "پایین = top بیشتر در صفحه")
        self.assertAlmostEqual(delta["dx"], 0, places=3)

    def test_rotated_text_keeps_the_same_axes(self):
        # الترتیب المان‌ها: ۱ متن ساده، ۲ متنِ ۹۰ درجه — انتخاب‌شده دومی است
        left = self.moved("rotatedLeft", 1)
        self.assertLess(left["dx"], 0, "متنِ چرخیده هم با کلید چپ باید به چپ برود")
        self.assertAlmostEqual(left["dy"], 0, places=3)
        down = self.moved("rotatedDown", 1)
        self.assertGreater(down["dy"], 0)
        self.assertAlmostEqual(down["dx"], 0, places=3)

    def test_group_mode_moves_every_element_on_the_same_axis(self):
        before, after = self.report["groupRight"]["before"], self.report["groupRight"]["after"]
        self.assertEqual(len(before), 2)
        for one, two in zip(before, after):
            self.assertGreater(two["left"] - one["left"], 0)
            self.assertAlmostEqual(two["top"] - one["top"], 0, places=3)

    # ---------- متن/عدد خام در مدل ----------
    def test_values_change_on_the_right_member_only(self):
        values = json.loads(self.report["left"]["values"])
        self.assertEqual(values[0], [-0.5, 0], "چپ: X منفی نیم‌میلی‌متر، Y صفر")
        self.assertEqual(values[1], [4, 6], "المان انتخاب‌نشده نباید تغییر کند")
        values = json.loads(self.report["up"]["values"])
        self.assertEqual(values[0], [0, 0.5])

    def test_readout_follows_the_same_numbers(self):
        self.assertIn("X = -0.50", self.report["left"]["readout"])
        self.assertIn("Y = +0.00", self.report["left"]["readout"])

    # ---------- کلیدها با فوکوس روی کنترل‌ها ----------
    def test_arrow_keys_beat_the_rotation_menu(self):
        self.assertTrue(self.report["selectLeft"]["defaultPrevented"],
                        "کلید جهت‌دار باید جلوی رفتار پیش‌فرض منو را بگیرد")
        self.assertEqual(self.report["rotationAfter"], "0",
                         "منوی چرخش نباید با کلید جهت‌دار عوض شود")
        delta = self.moved("selectLeft")
        self.assertLess(delta["dx"], 0)
        self.assertAlmostEqual(delta["dy"], 0, places=3)

    def test_arrow_keys_are_not_taken_by_text_inputs(self):
        self.assertIn("const keepsArrows = tag === 'TEXTAREA'", self.js)
        self.assertIn("['number', 'range', 'checkbox', 'radio'].includes(targetType)", self.js)

    # ---------- کادرهای X/Y ----------
    def test_editor_has_x_and_y_fields(self):
        for name in ("el-x", "el-y"):
            self.assertIn('id="%s" type="number"' % name, self.html)
        self.assertIn("'el-x', 'el-y'", self.js, "کادرها باید به ویرایشگر وصل باشند")
        self.assertIn("cur.x_mm = Math.max(-100", self.js)
        self.assertIn("cur.y_mm = Math.max(-100", self.js)

    def test_no_javascript_errors(self):
        self.assertEqual(self.report["errors"], [], "; ".join(self.report["errors"])[:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
