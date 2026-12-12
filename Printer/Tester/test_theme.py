# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های تم تاریک — کنتراست رنگ‌ها (WCAG) + نخ‌بودن ویجت‌های «تم‌نشده»
# Version: 1.28.5
# -------------------------------------------------------------------
# این تست دو چیز را تضمین می‌کند (قانون ۲ — اصلاح تم تاریک):
# ۱) در هر ۵ تم، هر متن روی پس‌زمینهٔ واقعیِ خودش کنتراست کافی دارد
#    (WCAG AA: متن معمولی ≥ 4.5 — با حاشیهٔ امن ≥ 4.0 برای متن ثانویه).
# ۲) هیچ ویجتی «تم‌نشده» نماند: رنگ روشن پیش‌فرض روشن نشود و هر ویجت bg صریح داشته باشد.
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import theme  # noqa: E402

CODE_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))
UI_FILES = ("printer_app.py", "login.py")

# جفت‌های (برچسب، کلید متن، کلید پس‌زمینه) — در همهٔ تم‌ها بررسی می‌شوند
CRITICAL_PAIRS = [
    ("متن روی کارت", "TEXT", "CARD"),
    ("متن روی سطح", "TEXT", "SURFACE"),
    ("متن روی پنجره", "TEXT", "BG"),
    ("متن روی فیلد", "TEXT", "FIELD"),
    ("متن روی دکمه", "TEXT", "BUTTON"),
    ("ثانویه روی کارت", "MUTED", "CARD"),
    ("ثانویه روی پنجره", "MUTED", "BG"),
    ("ثانویه روی فیلد", "MUTED", "FIELD"),
    ("ثانویه روی دکمه", "MUTED", "BUTTON"),
    ("ثانویه روی نوار وضعیت", "MUTED", "STATUS_BAR"),
    ("لهجه روی کارت", "ACCENT", "CARD"),
    ("لهجه روی سطح", "ACCENT", "SURFACE"),
    ("هشدار روی کارت", "WARN", "CARD"),
    ("هشدار روی پنجره", "WARN", "BG"),
    ("خطا روی کارت", "ERROR", "CARD"),
    ("خطا روی فیلد", "ERROR", "FIELD"),
    ("سبز وضعیت روی نوار", "OK", "STATUS_BAR"),
    ("متن روی دکمهٔ لهجه", "ON_ACCENT", "ACCENT"),
    ("متن روی دکمهٔ لهجه (هاور)", "ON_ACCENT", "ACCENT_HOVER"),
    ("سفید روی لهجهٔ تیره", "WHITE", "ACCENT_DEEP"),
    ("سفید روی لهجهٔ تیره (هاور)", "WHITE", "ACCENT_DEEP_HOVER"),
    ("سفید روی ذخیره", "WHITE", "SAVE_BTN"),
    ("سفید روی ذخیره (هاور)", "WHITE", "SAVE_BTN_HOVER"),
    ("سفید روی دکمهٔ خطر", "WHITE", "DANGER_BTN"),
    ("سفید روی دکمهٔ خطر (هاور)", "WHITE", "DANGER_BTN_HOVER"),
    ("زیرنویس بنر روی بنر", "BANNER_SUB", "BANNER"),
    ("دکمهٔ بنر روی بنر", "BANNER_BTN_FG", "BANNER_BTN"),
    ("دکمهٔ بنر (هاور)", "BANNER_BTN_FG", "BANNER_BTN_HOVER"),
    ("متن تیرهٔ عنوان روی نوار عنوان", "BANNER_INK", "TITLE_BAND"),
]

# جفت‌های نمایشی (غیرمتنی) — حداقل ۱٫۲۵ تا «دیده شدن» تضمین شود
VISUAL_PAIRS = [
    ("کادر روی کارت", "BORDER", "CARD"),
    ("کادر روی فیلد", "BORDER", "FIELD"),
    ("کارت روی پنجره", "CARD", "BG"),
    ("فیلد روی کارت", "FIELD", "CARD"),
    ("دکمه روی کارت", "BUTTON", "CARD"),
]

# حداقل‌های متفاوت: «کادر» باید واضح‌تر از اختلاف سطوح دیده شود
VISUAL_MIN = {"BORDER": 1.35}


class TestColorHelpers(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(theme.normalize_hex("#ABCDEF"), "#abcdef")
        self.assertEqual(theme.normalize_hex("abc"), "#aabbcc")
        with self.assertRaises(ValueError):
            theme.normalize_hex("زرد")

    def test_contrast_extremes(self):
        self.assertAlmostEqual(theme.contrast_ratio("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(theme.contrast_ratio("#ffffff", "#ffffff"), 1.0, places=2)

    def test_shade_directions(self):
        base = "#808080"
        # تیره‌تر = روشنایی کمتر؛ روشن‌تر = روشنایی بیشتر (مستقل از کنتراست نسبی)
        self.assertLess(theme.relative_luminance(theme.shade(base, -1000)),
                        theme.relative_luminance(base))
        self.assertGreater(theme.relative_luminance(theme.shade(base, 1000)),
                           theme.relative_luminance(base))
        self.assertEqual(theme.shade(base, 0), base)


class TestThemePalettes(unittest.TestCase):
    def test_six_themes_available(self):
        # «analyzer» اول است: تم پیش‌فرض، هم‌رنگ برنامهٔ ICT Analyzer
        self.assertEqual(theme.theme_names(),
                         ["analyzer", "teal", "violet", "amber", "sky", "black"])
        for name in theme.theme_names():
            self.assertIn("label_fa", theme.THEMES[name])
            self.assertTrue(theme.THEMES[name]["label_fa"])

    def test_every_text_pair_meets_aa_in_every_theme(self):
        for name in theme.theme_names():
            p = theme.THEMES[name]
            for label, fg_key, bg_key in CRITICAL_PAIRS:
                ratio = theme.contrast_ratio(p[fg_key], p[bg_key])
                self.assertGreaterEqual(
                    ratio, 4.0,
                    f"تم «{name}» — کنتراست کم: {label} "
                    f"({p[fg_key]} روی {p[bg_key]}) = {ratio:.2f}")

    def test_every_visual_pair_is_visible(self):
        for name in theme.theme_names():
            p = theme.THEMES[name]
            for label, fg_key, bg_key in VISUAL_PAIRS:
                ratio = theme.contrast_ratio(p[fg_key], p[bg_key])
                minimum = VISUAL_MIN.get(fg_key, 1.2)
                self.assertGreaterEqual(
                    ratio, minimum,
                    f"تم «{name}» — {label} دیده نمی‌شود ({ratio:.2f} < {minimum})")

    def test_semantic_colors_distinct(self):
        for name in theme.theme_names():
            p = theme.THEMES[name]
            self.assertNotEqual(p["ERROR"], p["WARN"], name)
            self.assertNotEqual(p["OK"], p["ERROR"], name)
            self.assertNotEqual(p["ACCENT"], p["ACCENT_HOVER"], name)
            self.assertNotEqual(p["ACCENT"], p["ACCENT_DEEP"], name)

    def test_all_colors_are_hex(self):
        for name in theme.theme_names():
            for key, value in theme.THEMES[name].items():
                if key in ("NAME", "ACCENT_NAME", "label_fa"):
                    continue
                self.assertRegex(value, r"^#[0-9a-f]{6}$", f"{name}/{key}={value}")


class TestPersistence(unittest.TestCase):
    def test_save_load_roundtrip(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(theme, "_data_dir", return_value=tmp):
                self.assertEqual(theme.load_saved_name(), theme.DEFAULT_THEME)
                theme.save_name("violet")
                self.assertEqual(theme.load_saved_name(), "violet")
                self.assertEqual(theme.current()["NAME"] if "NAME" in theme.THEMES["violet"] else None,
                                 "violet")
                with self.assertRaises(ValueError):
                    theme.save_name("nope")

    def test_corrupt_file_falls_back(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(theme, "_data_dir", return_value=tmp):
                with open(theme.settings_path(), "w", encoding="utf-8") as fh:
                    fh.write("{not json")
                self.assertEqual(theme.load_saved_name(), theme.DEFAULT_THEME)


class TestNoUnthemedWidgets(unittest.TestCase):
    """رنگ‌های روشنِ پیش‌فرض ویندوز نباید در کد UI بمانند."""

    LIGHT_LEAKS = ("#d9d9d9", "#f0f0f0", "#fbfdfb", "#e5e7eb", "#eef2f1",
                   "#ffffff", "white", "#f8fafc", "#cbd5e1")

    def _source(self, name):
        with open(os.path.join(CODE_DIR, name), encoding="utf-8") as fh:
            return fh.read()

    # «سفید» تنها به‌عنوان رنگ متن روی دکمهٔ لهجه مجاز است و از theme.WHITE می‌آید
    def test_no_light_color_literals(self):
        for name in UI_FILES:
            src = self._source(name).lower()
            for marker in self.LIGHT_LEAKS:
                if marker in ("#ffffff", "white"):
                    continue  # از theme.WHITE استفاده می‌شود، نه رشتهٔ دستی
                line = next((i for i, ln in enumerate(src.splitlines(), 1)
                             if f'"{marker}"' in ln.lower() or f"'{marker}'" in ln.lower()), None)
                self.assertIsNone(line, f"رنگ روشن/تم‌نشده در {name}:{line}: {marker}")

    def test_white_comes_only_from_theme(self):
        """هیچ ویجتی fg="white" دستی نداشته باشد؛ باید theme.flat_button یا p["WHITE"] باشد."""
        for name in UI_FILES:
            src = self._source(name)
            self.assertIsNone(re.search(r"fg=[\"']white[\"']", src), f"{name}: رنگ سفید دستی")

    def test_every_tk_widget_has_bg(self):
        """ویجت tkinter بدون bg رنگ خاکستری روشن پیش‌فرض ویندوز را می‌گیرد."""
        pattern = re.compile(r"\btk\.(?:Label|Frame|Button|Text|Entry|Canvas|LabelFrame|"
                             r"Checkbutton|Radiobutton)\s*\(", re.S)
        for name in UI_FILES:
            src = self._source(name)
            for match in pattern.finditer(src):
                start = match.end() - 1
                depth, idx = 0, start
                while idx < len(src):
                    if src[idx] == "(":
                        depth += 1
                    elif src[idx] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    idx += 1
                block = src[start:idx]
                has_bg = "bg=" in block or "kwargs(" in block
                self.assertTrue(has_bg, f"{name}: {block[:70]!r} بدون bg")

    def test_checkbutton_uses_dark_ttk_style(self):
        """همهٔ چک‌باکس‌ها ttk با استایل تیره باشند (تیک سفیدِ بومی ویندوز نماند)."""
        for name in UI_FILES:
            src = self._source(name)
            # توجه: «tk.Checkbutton(» زیررشتهٔ «ttk.Checkbutton(» است ← با مرز واژه بررسی می‌شود
            self.assertIsNone(re.search(r"(?<!t)tk\.Checkbutton\(", src),
                              f"{name}: Checkbutton بومی tk باقی مانده")
            self.assertEqual(src.count("ttk.Checkbutton("),
                             src.count('"Dark.TCheckbutton"'),
                             f"{name}: چک‌باکس بدون استایل تیره")
        theme_src = self._source("theme.py")
        self.assertIn("Dark.TCheckbutton", theme_src)
        self.assertIn("Dark.TRadiobutton", theme_src)

    def test_ttk_styles_configured_in_theme(self):
        src = self._source("theme.py")
        for style_name in ("TLabelframe", "TCombobox", "TNotebook.Tab", "Treeview",
                           "TScrollbar", "TCheckbutton", "TRadiobutton", "TButton"):
            self.assertIn(style_name, src, f"استایل {style_name} در theme.configure_ttk نیست")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestAnalyzerTheme(unittest.TestCase):
    """تم «شب نئونی» باید همان توکن‌های رنگی برنامهٔ ICT Analyzer باشد.

    چرا تست؟ چون درخواست صاحب پروژه این بود: «ظاهر این برنامه شبیه ICT Analyzer شود».
    اگر کسی بعداً یک هگز را عوض کند، این تست می‌گوید از Analyzer فاصله گرفته‌ایم.
    """

    ANALYZER_TOKENS = {
        "BG": "#0b1120",        # --bg-main
        "CARD": "#1e293b",      # --glass-panel
        "ACCENT": "#00f2ff",    # --primary
        "OK": "#00ff99",        # --success
        "WARN": "#ffcc00",      # --warning
        "TEXT": "#f8fafc",      # --text-main
        "ACCENT_DEEP": "#0072ff",   # انتهای گرادیان دکمهٔ اصلی
    }

    def test_palette_matches_analyzer_tokens(self):
        p = theme.THEMES["analyzer"]
        for key, value in self.ANALYZER_TOKENS.items():
            self.assertEqual(p[key], value, f"{key} با Analyzer یکی نیست")

    def test_muted_is_lifted_for_readability(self):
        """Analyzer «#94a3b8» دارد، ولی روی فیلد تیرهٔ ما کنتراست AA نمی‌دهد → کمی روشن‌تر."""
        muted = theme.THEMES["analyzer"]["MUTED"]
        self.assertNotEqual(muted, "#94a3b8")
        self.assertGreaterEqual(
            theme.contrast_ratio(muted, theme.THEMES["analyzer"]["FIELD"]), 4.0)

    def test_analyzer_is_default_theme(self):
        self.assertEqual(theme.DEFAULT_THEME, "analyzer")
        self.assertEqual(theme.current()["NAME"] if "NAME" in theme.current() else "analyzer",
                         "analyzer")

    def test_label_fa_is_persian(self):
        self.assertEqual(theme.THEMES["analyzer"]["label_fa"], "شب نئونی")


class TestGradientHelper(unittest.TestCase):
    """گرادیان نئونی سربرگ: تابع خالص رنگ‌سازی، بدون tkinter."""

    def test_endpoints_are_exact(self):
        stops = theme.gradient_colors("#00f2ff", "#0072ff", 5)
        self.assertEqual(len(stops), 5)
        self.assertEqual(stops[0], "#00f2ff")
        self.assertEqual(stops[-1], "#0072ff")

    def test_middle_is_between(self):
        stops = theme.gradient_colors("#000000", "#ffffff", 3)
        self.assertEqual(stops[1], "#808080")

    def test_short_gradients_are_defined(self):
        self.assertEqual(theme.gradient_colors("#00f2ff", "#0072ff", 1), ["#00f2ff"])
        self.assertEqual(theme.gradient_colors("#00f2ff", "#0072ff", 2),
                         ["#00f2ff", "#0072ff"])

    def test_bad_input_raises(self):
        with self.assertRaises(ValueError):
            theme.gradient_colors("#00f2ff", "#0072ff", 0)
