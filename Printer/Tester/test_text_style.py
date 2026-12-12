# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست سبک متن (ضخیم/مورب/زیرخط/خط‌خورده) — بدون tkinter و بدون ویندوز
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): قرارداد سبکِ متن در یک‌جا سنجیده می‌شود.

خواستهٔ صاحب پروژه (۱.۴۵.۰): «کنار اندازهٔ فونت، چهار آیکون باشد — ضخیم، مورب،
زیرخط و خط‌خورده — و همان چیزی که انتخاب می‌کنم چاپ شود.»

رابط کاربری فارسی است، ولی داده‌ای که ذخیره/منتقل می‌شود باید یک قالب ثابت
داشته باشد؛ این تست همان قالب را قفل می‌کند:

  ۱) ذخیره‌سازی: رشتهٔ کوتاه ``"bold,italic"`` با ترتیب ثابت (kv و ستون `style`).
  ۲) خواندن: هر ورودی (None/دیکشنری/رشتهٔ فارسی‌نویسه/فهرست) بی‌خطا تفسیر شود.
  ۳) خروجی چاپ: ویندوز وزن ۷۰۰ و bool می‌خواهد؛ Tk ``overstrike`` می‌خواهد؛
     وب CSS می‌خواهد. هر سه این‌جا ترجمه و تست شده‌اند.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import helpers  # noqa: E402
import text_style  # noqa: E402

PLAIN = ""


def text_style_source():
    with open(text_style.__file__, encoding="utf-8") as fh:
        return fh.read()


class TestContract(unittest.TestCase):
    def test_keys_have_fixed_order(self):
        self.assertEqual(text_style.KEYS, ("bold", "italic", "underline", "strike"))

    def test_every_key_has_a_persian_label(self):
        for key in text_style.KEYS:
            label = text_style.LABELS[key]
            self.assertTrue(label.strip())
            self.assertNotRegex(label, r"[A-Za-z]")   # رابط فارسی است

    def test_empty_helper_is_a_fresh_dict(self):
        first = text_style.empty()
        first["bold"] = True
        self.assertFalse(text_style.empty()["bold"])


class TestNormalize(unittest.TestCase):
    def test_none_and_empty_mean_plain(self):
        for value in (None, PLAIN, "   ", "plain", "off", "none", "0"):
            self.assertEqual(text_style.to_string(value), "", value)
            self.assertTrue(text_style.is_plain(value))

    def test_round_trip(self):
        for value in ("bold", "italic", "underline", "strike", "bold,strike",
                      "bold,italic,underline,strike"):
            self.assertEqual(text_style.to_string(value), value)

    def test_order_is_normalized(self):
        self.assertEqual(text_style.to_string("strike,italic,bold"), "bold,italic,strike")
        self.assertEqual(text_style.to_string("underline,bold"), "bold,underline")

    def test_separators_are_tolerated(self):
        for value in ("bold italic", "bold+italic", "bold;italic", " BOLD , italic "):
            self.assertEqual(text_style.to_string(value), "bold,italic", value)

    def test_aliases(self):
        self.assertEqual(text_style.to_string("b,i"), "bold,italic")
        self.assertEqual(text_style.to_string("u"), "underline")
        for alias in ("s", "strikethrough", "strikeout", "line-through", "linethrough"):
            self.assertEqual(text_style.to_string(alias), "strike", alias)

    def test_unknown_words_are_ignored(self):
        self.assertEqual(text_style.to_string("bold,blink,shine"), "bold")
        self.assertEqual(text_style.to_string("blink"), "")

    def test_dict_input(self):
        self.assertEqual(text_style.to_string({"bold": True, "italic": False,
                                               "underline": 1, "strike": 0}),
                         "bold,underline")
        self.assertEqual(text_style.to_string({"strikeout": True}), "strike")
        self.assertEqual(text_style.to_string({"bold": "on", "italic": "off"}), "bold")
        self.assertEqual(text_style.to_string({}), "")

    def test_form_style_dict_with_unknown_keys_is_safe(self):
        self.assertEqual(text_style.from_form({"bold": "1", "colour": "red"}), "bold")

    def test_list_input(self):
        self.assertEqual(text_style.to_string(["bold", "underline"]), "bold,underline")
        self.assertEqual(text_style.to_string(("italic",)), "italic")

    def test_bool_input_means_bold(self):
        self.assertEqual(text_style.to_string(True), "bold")
        self.assertEqual(text_style.to_string(False), "")

    def test_normalize_always_returns_all_keys(self):
        for value in (None, "bold", {"strike": True}, ["italic"], True):
            flags = text_style.normalize(value)
            self.assertEqual(set(flags), set(text_style.KEYS))
            self.assertTrue(all(isinstance(flag, bool) for flag in flags.values()))

    def test_is_plain(self):
        self.assertTrue(text_style.is_plain(""))
        self.assertFalse(text_style.is_plain("underline"))


class TestPersianLabel(unittest.TestCase):
    def test_plain_label(self):
        self.assertEqual(text_style.label(None), "ساده")
        self.assertEqual(text_style.label(""), "ساده")

    def test_single_labels(self):
        self.assertEqual(text_style.label("bold"), "ضخیم")
        self.assertEqual(text_style.label("italic"), "مورب")
        self.assertEqual(text_style.label("underline"), "زیرخط")
        self.assertEqual(text_style.label("strike"), "خط‌خورده")

    def test_combined_label_follows_the_fixed_order(self):
        self.assertEqual(text_style.label("strike,bold"), "ضخیم، خط‌خورده")
        self.assertEqual(text_style.label("bold,italic,underline,strike"),
                         "ضخیم، مورب، زیرخط، خط‌خورده")

    def test_label_has_no_forward_arrow(self):
        """قانون RTL: در جملهٔ فارسی از ← استفاده شود، نه →."""
        self.assertNotIn("\u2192", text_style.label("bold,italic,underline,strike"))


class TestPrintOutputs(unittest.TestCase):
    """سه مصرف‌کنندهٔ سبک: GDI ویندوز، پیش‌نمایش Tk، پیش‌نمایش وب."""

    def test_windows_font_flags(self):
        plain = text_style.font_flags(None)
        self.assertEqual(plain, {"weight": 400, "italic": False,
                                 "underline": False, "strikeout": False})
        bold = text_style.font_flags("bold")
        self.assertEqual(bold["weight"], 700)          # FW_BOLD، نه True
        all_on = text_style.font_flags("bold,italic,underline,strike")
        self.assertEqual(all_on, {"weight": 700, "italic": True,
                                  "underline": True, "strikeout": True})

    def test_css(self):
        self.assertEqual(text_style.to_css(None),
                         "font-weight:400;font-style:normal;text-decoration:none")
        self.assertEqual(text_style.to_css("italic"),
                         "font-weight:400;font-style:italic;text-decoration:none")
        self.assertEqual(text_style.to_css("bold,underline,strike"),
                         "font-weight:700;font-style:normal;"
                         "text-decoration:underline line-through")

    def test_tk_options(self):
        self.assertEqual(text_style.tk_options(None), "")
        self.assertEqual(text_style.tk_options("bold,italic"), "bold italic")
        self.assertEqual(text_style.tk_options("strike"), "overstrike")
        self.assertEqual(text_style.tk_options("underline,strike"),
                         "underline overstrike")

    def test_tk_font_tuple(self):
        self.assertEqual(text_style.tk_font_tuple("Vazirmatn", 34, None),
                         ("Vazirmatn", 34))
        self.assertEqual(text_style.tk_font_tuple("Vazirmatn", 34, "bold"),
                         ("Vazirmatn", 34, "bold"))

    def test_printing_module_uses_the_same_mapping(self):
        import printing
        self.assertIn("text_style", dir(printing))
        source = open(printing.__file__, encoding="utf-8").read()
        # ۱.۴۸.۰: نگاشتِ سبک→فونت در `text_style.font_specs` است (همان‌جا آزموده می‌شود)
        self.assertIn("create_label_font(win32ui, PRINT_FONT, font_height_px, style)", source)
        self.assertIn("text_style.font_specs(name, height_px, style)", source)
        self.assertIn("def font_specs(name, height_px, style=None, quality=1):",
                      text_style_source())

    def test_print_label_accepts_style(self):
        import inspect
        import printing
        for func in (printing.print_label, printing._print_label_impl):
            self.assertIn("style", inspect.signature(func).parameters,
                          func.__name__)


class TestWitnessStorage(unittest.TestCase):
    """سبکِ هر کد شاهد جدا ذخیره می‌شود (ستون `style` در `witness_samples`)."""

    def setUp(self):
        import tempfile
        import witness_store
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "witness.db")
        self.store = witness_store.WitnessStore(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def _save(self, style, code="W-100"):
        return self.store.save({"code": code, "title": "نمونه", "template": "کد: {code}",
                                "font_px": "", "offset_x_mm": "0", "offset_y_mm": "0",
                                "style": style})

    def test_style_is_stored_and_normalized(self):
        self.assertTrue(self._save("italic,bold")["ok"])
        row = self.store.list()[0]
        self.assertEqual(row["style"], "bold,italic")
        self.assertEqual(text_style.label(row["style"]), "ضخیم، مورب")

    def test_update_style_only_touches_the_style(self):
        self._save("bold")
        sample_id = self.store.list()[0]["id"]
        result = self.store.update_style(sample_id, "", "underline,strike")
        self.assertTrue(result["ok"])
        row = self.store.list()[0]
        self.assertEqual(row["style"], "underline,strike")
        self.assertEqual(row["title"], "نمونه")
        self.assertEqual(row["template"], "کد: {code}")

    def test_plain_style_is_empty_string(self):
        self._save("plain")
        self.assertEqual(self.store.list()[0]["style"], "")

    def test_two_codes_keep_their_own_style(self):
        self._save("bold", "W-100")
        self._save("italic", "W-200")
        styles = {row["code"]: row["style"] for row in self.store.list()}
        self.assertEqual(styles, {"W-100": "bold", "W-200": "italic"})


class FakeWin32Ui:
    """pywin32 جعلیِ سخت‌گیر: فقط کلیدهای LOGFONT واقعی را می‌پذیرد.

    همان باگ ۱.۴۸.۰ را بازتولید می‌کند: `strikeout` (حروف کوچک) خطا می‌دهد و
    `strikeOut` درست است. اگر کد دوباره نامِ غلط بفرستد، این تست قرمز می‌شود.
    """

    def __init__(self):
        self.calls = []
        self.created = []

    def CreateFont(self, spec):
        self.calls.append(dict(spec))
        allowed = {"name", "height", "width", "escapement", "orientation", "weight",
                   "italic", "underline", "strikeOut", "charSet", "outPrecision",
                   "clipPrecision", "quality", "pitchAndFamily", "faceName"}
        unknown = set(spec) - allowed
        if unknown:
            raise TypeError(f"invalid keyword argument: {sorted(unknown)[0]}")
        obj = {"spec": dict(spec)}
        self.created.append(obj)
        return obj


class TestFontCreation148(unittest.TestCase):
    """۱.۴۸.۰ — «اندازهٔ فونت دیگر کار نمی‌کند» با باگ pywin32 در نگه‌داشتنِ سبک."""

    def setUp(self):
        import printing
        self.printing = printing

    def test_first_spec_is_accepted_by_pywin32_and_keeps_the_size(self):
        fake = FakeWin32Ui()
        font, errors = self.printing.create_label_font(fake, "Vazirmatn", 48, "bold,strike")
        self.assertIsNotNone(font, "فونت ساخته نشد — اندازهٔ چاپ بی‌اثر می‌شود")
        self.assertEqual(errors, [])
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(fake.calls[0]["height"], -48)
        self.assertEqual(fake.calls[0]["weight"], 700)
        self.assertTrue(fake.calls[0]["strikeOut"])
        self.assertNotIn("strikeout", fake.calls[0])

    def test_strike_is_translated_to_the_official_key(self):
        specs = text_style.font_specs("Vazirmatn", 34, "strike")
        self.assertTrue(specs[0]["strikeOut"])
        self.assertEqual(specs[0]["height"], -34)
        self.assertEqual(specs[0]["name"], "Vazirmatn")

    def test_a_stricter_driver_still_gets_a_font_with_the_right_size(self):
        class Stricter(FakeWin32Ui):
            def CreateFont(self, spec):
                self.calls.append(dict(spec))
                if set(spec) - {"name", "height", "quality"}:
                    raise TypeError("only name/height/quality are accepted")
                obj = {"spec": dict(spec)}
                self.created.append(obj)
                return obj

        fake = Stricter()
        font, errors = self.printing.create_label_font(fake, "Vazirmatn", 22, "bold")
        self.assertIsNotNone(font, "با درایور سخت‌گیر هم باید فونت ساخته شود")
        self.assertEqual(font["spec"]["height"], -22)
        self.assertTrue(errors, "خطاهای تلاش‌های قبلی باید گزارش شوند")

    def test_every_spec_carries_the_requested_size(self):
        for style in ("", "bold", "bold,italic,underline,strike"):
            for spec in text_style.font_specs("Vazirmatn", 60, style):
                self.assertEqual(spec["height"], -60, style)
                self.assertEqual(spec["name"], "Vazirmatn")

    def test_no_font_module_never_raises(self):
        font, errors = self.printing.create_label_font(None, "Vazirmatn", 30, "bold")
        self.assertIsNone(font)
        self.assertTrue(errors)

    def test_print_label_uses_the_helper(self):
        src = open(os.path.join(helpers.CODE_DIR, "printing.py"), encoding="utf-8").read()
        self.assertIn("font, _font_errors = create_label_font(win32ui, PRINT_FONT, font_height_px, style)", src)
        self.assertIn("hDC.SelectObject(font)", src)
        self.assertNotIn('"strikeout": style_flags', src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
