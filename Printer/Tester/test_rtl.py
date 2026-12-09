# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های راست‌به‌چپ (RTL) — نمایش درست فارسی در همهٔ بخش‌ها
# Version: 1.28.4
# -------------------------------------------------------------------
"""تست‌های RTL (v1.28.0) — نمایش درست فارسی در همهٔ بخش‌ها.

پوشش:
  ۱) توابع هستهٔ RTL در theme: strip_bidi / rtl / ltr_locked / wrap_ltr_runs /
     fix_fa_range / display / ui — رفتار درست با فارسی، لاتین و ترکیبی.
  ۲) قاعدهٔ نمایش: هر متن فارسی که به کاربر نشان داده می‌شود باید جهت RTL داشته باشد.
  ۳) سلامت کد: هر پنجره/پیام فارسی باید از theme عبور کند؛ بازهٔ فارسی وارونه
     («۲۰ تا ۵») و فلش راست در جملهٔ فارسی نباید در متن‌های رابط بماند.
  ۴) بازرسی فایل واقعی printer_app/login: عنوان‌ها RTL، ورودی‌ها با جهت صریح.
"""
import ast
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402
import theme  # noqa: E402
from helpers import CODE_DIR, has_bidi_controls, visible_text  # noqa: E402

FA = re.compile(r"[\u0600-\u06FF]")
UI_WRAPPERS = ("ui", "rtl", "display")


def _extract_widget_texts(filename):
    """همهٔ text= های ثابت فارسی در یک فایل: [(نام فایل، خط، متن), ...]."""
    path = os.path.join(CODE_DIR, filename)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg == "text" and isinstance(kw.value, ast.Constant):
                value = kw.value.value
                if isinstance(value, str) and FA.search(value):
                    found.append((filename, node.lineno, value))
    return found


class TestRtlCore(unittest.TestCase):
    """توابع هستهٔ RTL — رفتار قطعی و قابل پیش‌بینی."""

    def test_rtl_wraps_persian_in_rtl_island(self):
        """RLE...PDF (نه RLM) — چون فقط این توالی نقطه را جابه‌جا می‌کند."""
        out = theme.rtl("گزارش چاپ")
        self.assertEqual(out[0], theme.RLE)
        self.assertEqual(out[-1], theme.PDF)
        self.assertEqual(visible_text(out), "گزارش چاپ")

    def test_rtl_leaves_latin_untouched(self):
        for text in ("PASS", "Board 1_260108.txt", "C:\\temp\\out.txt", ""):
            self.assertEqual(theme.rtl(text), text)

    def test_rtl_is_idempotent(self):
        """دو بار rtl نباید دو RLM بسازد یا علامت اضافه کند."""
        once = theme.rtl("سلام")
        self.assertEqual(theme.rtl(once), once)

    def test_strip_bidi_removes_every_control(self):
        for ch in theme.BIDI_MARKS:
            self.assertFalse(has_bidi_controls(theme.strip_bidi(f"a{ch}b")))

    def test_strip_bidi_keeps_visible_text(self):
        mixed = f"{theme.RLM}چاپ{theme.LRM} شد ۲۰{theme.RLM}۰"
        self.assertEqual(visible_text(theme.strip_bidi(mixed)),
                         visible_text(mixed))

    def test_rtl_accepts_none_and_numbers(self):
        self.assertEqual(theme.rtl(None), "")
        self.assertEqual(theme.rtl(12345), "12345")

    def test_ltr_locked_wraps_in_isolate(self):
        out = theme.ltr_locked("POSTEK C168/300s")
        self.assertEqual(out[0], "\u202a")
        self.assertEqual(out[-1], "\u202c")
        self.assertIn("POSTEK C168/300s", visible_text(out))

    def test_wrap_ltr_runs_wraps_paths_inside_persian(self):
        """مسیر/نام فایل داخل جملهٔ فارسی باید ایزوله شود (نه تکه‌تکه)."""
        out = theme.wrap_ltr_runs("فایل D:/ICT Reports/Board 1.txt ذخیره شد")
        self.assertIn("\u202aD:/ICT Reports/Board 1.txt\u202c", out)
        self.assertIn("ذخیره شد", visible_text(out))

    def test_wrap_ltr_runs_leaves_short_latin_alone(self):
        """کلمهٔ کوتاه/عدد لاتین نباید ایزوله شود — وگرنه جمله پر از علامت می‌شود."""
        out = theme.wrap_ltr_runs("جایگاه X=12mm Y=8mm ثبت شد")
        self.assertEqual(visible_text(out), "جایگاه X=12mm Y=8mm ثبت شد")
        self.assertNotIn("\u202a", out)

    def test_ui_helper_is_complete_pipeline(self):
        """theme.ui باید هم RLM بدهد هم مسیر ویندوزی را ایزوله کند."""
        out = theme.ui("تاریخچه: D:\\ICT Reports\\h.csv")
        self.assertEqual(out[0], theme.RLE)
        self.assertIn("\u202aD:\\ICT Reports\\h.csv\u202c", out)

    def test_ui_helper_keeps_latin_only_text_unchanged(self):
        self.assertEqual(theme.ui("PASS"), "PASS")

    def test_fix_fa_range_reorders_only_when_descending(self):
        self.assertEqual(theme.fix_fa_range("فاصله ۲۰ تا ۵ میلی‌متر"),
                         "فاصله ۵ تا ۲۰ میلی‌متر")
        self.assertEqual(theme.fix_fa_range("فاصله ۵ تا ۲۰ میلی‌متر"),
                         "فاصله ۵ تا ۲۰ میلی‌متر")

    def test_fix_fa_range_ignores_latin_numbers(self):
        text = "از 20 تا 5 درصد"
        self.assertEqual(theme.fix_fa_range(text), text)

    def test_rtl_text_sets_justify_tag(self):
        """tk.Text گزینهٔ justify ندارد → راست‌چینی فقط با تگ ممکن است."""
        calls = []

        class FakeText:
            def tag_configure(self, *a, **k): calls.append(("configure", k))
            def tag_add(self, *a, **k): calls.append(("add", a))
            def bind(self, *a, **k): calls.append(("bind", a))

        theme.rtl_text(FakeText(), "right")
        config = [c[1] for c in calls if c[0] == "configure"][0]
        self.assertEqual(config["justify"], "right")
        # تگ باید روی کل متن اعمال شده باشد
        added = [c[1] for c in calls if c[0] == "add"][0]
        self.assertEqual(added[1:], ("1.0", "end"))
        # با تایپ تازه هم دوباره اعمال شود
        self.assertTrue(any(c[0] == "bind" for c in calls))

    def test_rtl_text_supports_left_for_latin_lists(self):
        """فهرست‌های لاتین (مثل فرم‌های درایور) باید بتوانند چپ‌چین شوند."""
        captured = {}

        class FakeText:
            def tag_configure(self, *a, **k): captured.update(k)
            def tag_add(self, *a, **k): pass
            def bind(self, *a, **k): pass

        theme.rtl_text(FakeText(), "left")
        self.assertEqual(captured["justify"], "left")

    def test_rtl_text_never_breaks_the_app(self):
        """اگر ویجت غیرمنتظره بود، برنامه نباید بشکند (ظاهر < پایداری نیست، ولی کرش نه)."""
        class Broken:
            def tag_configure(self, *a, **k): raise RuntimeError("boom")

        self.assertIsNotNone(theme.rtl_text(Broken()))

    def test_display_combines_cleanup_and_rlm(self):
        out = theme.display("بازه ۲۰ تا ۵")
        self.assertEqual(out[0], theme.RLE)
        self.assertIn("۵ تا ۲۰", out)
        self.assertFalse(has_bidi_controls(visible_text(out)))


class TestRtlSourceHealth(unittest.TestCase):
    """سلامت فایل‌های نمایشی — قاعده‌های استاتیک (بدون GUI)."""

    UI_FILES = ("printer_app.py", "login.py")

    def _source(self, name):
        with open(os.path.join(CODE_DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def test_ui_titles_are_rtl_wrapped(self):
        """همهٔ title() ها با theme.rtl ساخته شوند تا نوار عنوان راست‌چین شود."""
        src = self._source("printer_app.py")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "title"
                    and node.args):
                arg = node.args[0]
                wrapped = (isinstance(arg, ast.Call)
                           and isinstance(arg.func, ast.Attribute)
                           and arg.func.attr == "rtl")
                self.assertTrue(wrapped,
                                f"title() بدون theme.rtl در خط {node.lineno}")

    def test_login_title_is_rtl_wrapped(self):
        """عنوان پنجرهٔ ورود هم باید RLM بگیرد (نوار عنوان ویندوز راست‌چین)."""
        self.assertIn("win.title(theme.rtl(", self._source("login.py"))

    def test_login_entries_are_right_justified(self):
        """ورودی‌های نام کاربری/رمز در صفحهٔ ورود باید راست‌چین باشند."""
        self.assertEqual(self._source("login.py").count('justify="right"'), 2,
                         "انتظار: هر دو ورودی صفحهٔ ورود راست‌چین باشند")

    def test_messagebox_messages_are_rtl_processed(self):
        """هر messagebox با متن فارسی باید پیامش از theme.ui/theme.rtl/theme.display رد شده باشد."""
        bad = []
        for name in self.UI_FILES:
            src = self._source(name)
            for node in ast.walk(ast.parse(src)):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "messagebox"):
                    continue
                if len(node.args) < 2:
                    continue
                arg = node.args[1]
                segment = ast.get_source_segment(src, arg) or ""
                if not FA.search(segment):
                    continue
                wrapped = (isinstance(arg, ast.Call)
                           and isinstance(arg.func, ast.Attribute)
                           and arg.func.attr in UI_WRAPPERS)
                if not wrapped:
                    bad.append(f"{name}:{node.lineno}")
        self.assertEqual(bad, [],
                         "messagebox بدون theme.ui/rtl:\n" + "\n".join(bad))

    def test_no_reversed_persian_range_in_ui_strings(self):
        """هیچ رشتهٔ رابط نباید بازهٔ فارسی وارونه داشته باشد (مثل «۳۰۰ تا ۵»)."""
        bad = []
        for name in self.UI_FILES:
            for node in ast.walk(ast.parse(self._source(name))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if theme.fix_fa_range(node.value) != node.value:
                        bad.append(f"{name}:{node.lineno}: {node.value[:50]}")
        self.assertEqual(bad, [], "بازهٔ فارسی وارونه:\n" + "\n".join(bad))

    def test_no_forward_arrow_between_persian_words(self):
        """در جملهٔ فارسی فلش باید چپ (←) باشد تا در ترتیب راست‌به‌چپ درست خوانده شود."""
        bad = []
        for name in self.UI_FILES:
            for node in ast.walk(ast.parse(self._source(name))):
                if not (isinstance(node, ast.Constant)
                        and isinstance(node.value, str)):
                    continue
                if FA.search(node.value) and "→" in node.value:
                    bad.append(f"{name}:{node.lineno}: {node.value[:60]}")
        self.assertEqual(bad, [], "فلش راست در جملهٔ فارسی:\n" + "\n".join(bad))

    def test_text_widgets_never_get_justify(self):
        """tk.Text گزینهٔ justify ندارد — دادنش خطای «unknown option -justify» می‌دهد.

        راست‌چینی Text تنها از گزینهٔ سراسری «*Text*justify» در theme.init_window
        می‌آید. این تست همان کرش واقعی ویندوز (v1.28.0) را می‌گیرد.
        """
        bad = []
        for name in self.UI_FILES:
            src = self._source(name)
            for node in ast.walk(ast.parse(src)):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "Text"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "tk"):
                    continue
                if any(kw.arg == "justify" for kw in node.keywords):
                    bad.append(f"{name}:{node.lineno}")
        self.assertEqual(bad, [],
                         "tk.Text با گزینهٔ ناموجود justify (TclError):\n"
                         + "\n".join(bad))

    def test_text_widgets_declare_direction(self):
        """هر Entry باید جهت صریح بگیرد؛ Text از option_add سراسری استفاده می‌کند.

        استثنا: ورودی‌های عددی/کوچک (width ≤ 6) که وسط‌چین‌اند.
        """
        src = self._source("printer_app.py")
        undeclared = []
        for node in ast.walk(ast.parse(src)):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("Entry", "Text")
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "tk"):
                continue
            # Text اصلاً گزینهٔ justify ندارد (تست جداگانه دارد) → از این بررسی خارج است
            if node.func.attr == "Text":
                continue
            kwargs = {kw.arg for kw in node.keywords if kw.arg}
            if "justify" in kwargs:
                continue
            width_num = next((kw.value.value for kw in node.keywords
                              if kw.arg == "width"
                              and isinstance(kw.value, ast.Constant)), 0)
            if width_num > 6:
                undeclared.append(f"خط {node.lineno} (width={width_num})")
        self.assertEqual(undeclared, [],
                         "Entry/Text بدون جهت صریح:\n" + "\n".join(undeclared))

    def test_all_persian_widget_texts_get_rlm(self):
        """هر متن فارسی که **واقعاً به ویجت** می‌رسد باید RLM داشته باشد.

        چرا؟ علامت‌های خنثی (. : ؟ !) جهتشان را از جهت پاراگراف می‌گیرند.
        بدون RLM پاراگراف چپ‌به‌راست فرض می‌شود و نقطه به سمت راست می‌پرد —
        همان چیزی که صاحب پروژه دید: «نقطه و دو نقطه می‌افتد پشتشان».

        این تست **زمان اجرا** را می‌سنجد (نه متن منبع را): قاعدهٔ مرکزی
        theme.install_rtl_texts() باید متن را در لحظهٔ ساخت ویجت اصلاح کند.
        """
        tkinter = helpers.install_fake_tkinter()
        theme.install_rtl_texts(tkinter, tkinter.ttk)
        probe = tkinter.Label(master=None, text="تنظیمات ذخیره شد.")
        self.assertTrue(probe._store["text"].startswith(theme.RLE),
                        "متن ویجت RLE نگرفت → نقطه سر جایش نمی‌افتد")

    def test_central_rule_covers_all_widget_kinds(self):
        """قاعدهٔ مرکزی باید Label/Button/Checkbutton/Radiobutton/LabelFrame/Toplevel را پوشش دهد."""
        tkinter = helpers.install_fake_tkinter()
        count = theme.install_rtl_texts(tkinter, tkinter.ttk)
        self.assertGreaterEqual(count, 7, "همهٔ انواع ویجت پوشش داده نشدند")
        for cls_name, attr in (("Button", "text"), ("Checkbutton", "text"),
                               ("LabelFrame", "text"), ("Toplevel", "title")):
            widget = getattr(tkinter, cls_name)(master=None, **{attr: "سلام."})
            self.assertTrue(widget._store[attr].startswith(theme.RLE),
                            f"{cls_name}.{attr} RLE نگرفت")

    def test_latin_texts_are_not_touched(self):
        """متن لاتین نباید RLM بگیرد (وگرنه جهت لاتین خراب می‌شود)."""
        tkinter = helpers.install_fake_tkinter()
        theme.install_rtl_texts(tkinter, tkinter.ttk)
        probe = tkinter.Label(master=None, text="PASS")
        self.assertEqual(probe._store["text"], "PASS")

    def test_install_is_idempotent(self):
        """دو بار نصب نباید متن را دوبار RLM بدهد."""
        tkinter = helpers.install_fake_tkinter()
        theme.install_rtl_texts(tkinter, tkinter.ttk)
        theme.install_rtl_texts(tkinter, tkinter.ttk)
        probe = tkinter.Label(master=None, text="سلام")
        self.assertEqual(probe._store["text"], theme.RLE + "سلام" + theme.PDF)

    def test_period_ends_up_on_the_left(self):
        """جوهر مشکل صاحب پروژه: نقطه و دو نقطه نباید «پشت» متن بیفتند.

        با RLE...PDF، الگوریتم دوطرفه متن را راست‌به‌چپ می‌چیند و نقطه در
        انتهای جمله — یعنی سمت **چپ** — می‌نشیند. با RLM این اتفاق نمی‌افتاد.
        """
        try:
            from bidi.algorithm import get_display
        except ImportError:  # pragma: no cover
            self.skipTest("python-bidi نصب نیست")
        for text, mark in (("چاپ شد.", "."), ("چاپ شد:", ":"),
                           ("سلام دنیا!", "!"), ("تست است؟", "؟")):
            visual = get_display(theme.rtl(text), base_dir="L")
            self.assertTrue(visual.startswith(mark),
                            f"{text!r} → {visual!r} (نقطه سمت چپ نیست)")

    def test_rlm_alone_was_not_enough(self):
        """شاهد رگرسیون: اگر کسی دوباره RLM برگرداند، این تست می‌شکند."""
        try:
            from bidi.algorithm import get_display
        except ImportError:  # pragma: no cover
            self.skipTest("python-bidi نصب نیست")
        visual = get_display(theme.RLM + "چاپ شد.", base_dir="L")
        self.assertFalse(visual.startswith("."),
                         "RLM نقطه را جابه‌جا کرد — پس این تست بی‌معنی شده")

    def test_helpers_module_is_used(self):
        """کمک‌تابع‌های مشترک تست واقعاً کار می‌کنند (جلوگیری از رگرسیون helpers)."""
        self.assertEqual(helpers.first_strong_direction(theme.rtl("سلام")), "rtl")
        self.assertTrue(has_bidi_controls(theme.rtl("سلام")))
        self.assertEqual(visible_text(theme.rtl("سلام")), "سلام")


if __name__ == "__main__":
    unittest.main(verbosity=2)
