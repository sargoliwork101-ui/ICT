# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ظاهر مدرن رابط Tk — نوار گرادیانی مشترک + ریتم تازهٔ ویجت‌ها
# Version: 1.48.0
# -------------------------------------------------------------------
"""ظاهر Tk را تا جای ممکن به ICT Analyzer نزدیک نگه می‌دارد (قانون ۲ — تست‌اول).

Tk ذاتاً گوشهٔ گرد و سایه ندارد؛ پس «مدرن‌سازی» یعنی:
  ۱) امضای بصری Analyzer (نوار گرادیانی سایان→آبی زیر سربرگ) در **همهٔ** پنجره‌ها،
     از یک تابع مشترک در `theme.py` (قانون ۴ — بدون کپی‌پیست).
  ۲) هیچ پنجره‌ای نوار تختِ قدیمیِ ۳ پیکسلی نسازد.
  ۳) جدول‌ها ردیف‌های بلندتر و خواناتر داشته باشند.

منطق برنامه اصلاً touched نمی‌شود؛ این‌ها فقط قرارداد ظاهری‌اند.
"""
import os
import re
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
sys.path.insert(0, CODE_DIR)

import helpers  # noqa: F401,E402
import theme  # noqa: E402  (قبل از نصب tkinter جعلی؛ وگرنه configure_ttk با no-op عوض می‌شود)

# مرجع واقعی استایل‌دهی را نگه می‌داریم تا با tkinter جعلی هم واقعاً اجرا شود
REAL_CONFIGURE_TTK = getattr(theme, "_ict_original_configure_ttk", theme.configure_ttk)

import tk_stubs  # noqa: E402

tk_stubs.install()

import tkinter as tk  # noqa: E402
from tk_stubs import CREATED, Canvas  # noqa: E402

WINDOWS = ("printer_app.py", "login.py", "users_admin.py")


def _source(name):
    with open(os.path.join(CODE_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class RecordingStyle:
    """ttk.Style جعلی که هر configure/map را ثبت می‌کند (بدون tkinter واقعی)."""

    def __init__(self):
        self.configured = {}
        self.mapped = {}

    def theme_use(self, _name):
        return "clam"

    def configure(self, name, **options):
        self.configured.setdefault(name, {}).update(options)

    def map(self, name, *args, **kwargs):
        self.mapped.setdefault(name, []).append((args, kwargs))


class TestNeonStripHelper(unittest.TestCase):
    def setUp(self):
        tk_stubs.install()
        CREATED.clear()

    def test_strip_is_a_gradient_canvas_bound_to_resize(self):
        parent = tk.Frame()
        strip = theme.neon_strip(parent, theme.current())
        self.assertIsInstance(strip, Canvas)
        self.assertEqual(strip.kw.get("height"), 4)
        self.assertEqual(strip.kw.get("highlightthickness"), 0)
        self.assertEqual(strip.pack_info.get("fill"), "x")
        self.assertIn("<Configure>", strip.binds, "با تغییر عرض دوباره کشیده نمی‌شود")
        self.assertTrue(strip.items, "گرادیان اولیه کشیده نشد")

    def test_resize_repaints_with_new_width(self):
        parent = tk.Frame()
        strip = theme.neon_strip(parent, theme.current())
        before = len(strip.items)
        strip.binds["<Configure>"](types.SimpleNamespace(width=60))
        self.assertTrue(strip.items)
        self.assertLess(len(strip.items), before, "عرض کمتر باید قطعه‌های کمتری بسازد")

    def test_strip_starts_with_theme_accent(self):
        parent = tk.Frame()
        strip = theme.neon_strip(parent, theme.current())
        self.assertEqual(strip.items[0][2]["fill"], theme.current()["ACCENT"])

    def test_strip_falls_back_to_current_palette(self):
        parent = tk.Frame()
        strip = theme.neon_strip(parent)
        self.assertEqual(strip.kw.get("bg"), theme.current()["ACCENT"])


class TestEveryWindowUsesTheSharedStrip(unittest.TestCase):
    def test_windows_call_the_helper(self):
        for name in WINDOWS:
            src = _source(name)
            self.assertTrue("theme.neon_strip(" in src,
                            f"{name}: نوار گرادیانی مشترک صدا زده نشد")

    def test_no_flat_accent_line_left(self):
        for name in WINDOWS:
            src = _source(name)
            self.assertIsNone(
                re.search(r'tk\.Frame\([^)]*bg=_P\["ACCENT"\][^)]*height=\d', src),
                f"{name}: نوار تختِ قدیمی هنوز ساخته می‌شود")

    def test_no_inline_gradient_canvas_left(self):
        """کد تکراری ساخت بوم گرادیان فقط باید داخل theme.py باشد."""
        for name in WINDOWS:
            src = _source(name)
            self.assertNotIn("paint_gradient(", src,
                             f"{name}: گرادیان را مستقیم می‌کشد؛ از theme.neon_strip استفاده کنید")


class TestModernTtkRhythm(unittest.TestCase):
    def setUp(self):
        # تست‌های قبلی ممکن است theme.configure_ttk را به no-op تبدیل کرده باشند.
        self._previous_configure_ttk = theme.configure_ttk
        theme.configure_ttk = REAL_CONFIGURE_TTK

    def tearDown(self):
        theme.configure_ttk = self._previous_configure_ttk

    def test_treeview_rows_are_taller(self):
        style = RecordingStyle()
        REAL_CONFIGURE_TTK(style, theme.current())
        self.assertGreaterEqual(style.configured["Treeview"]["rowheight"], 28,
                                "ردیف‌های جدول باید بلندتر و خواناتر باشند")

    def test_known_styles_are_still_configured(self):
        style = RecordingStyle()
        REAL_CONFIGURE_TTK(style, theme.current())
        for name in ("TButton", "TCombobox", "TNotebook.Tab", "Treeview",
                     "Treeview.Heading", "TScrollbar", "Dark.TCheckbutton"):
            self.assertIn(name, style.configured, f"استایل {name} پیکربندی نشد")

    def test_tabs_and_buttons_have_breathing_room(self):
        style = RecordingStyle()
        REAL_CONFIGURE_TTK(style, theme.current())
        tab_padding = style.configured["TNotebook.Tab"]["padding"]
        self.assertGreaterEqual(tab_padding[0], 16)
        self.assertGreaterEqual(tab_padding[1], 8)
        self.assertGreaterEqual(style.configured["TButton"]["padding"], 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
