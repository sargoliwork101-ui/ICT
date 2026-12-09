# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های یکپارچگی لایهٔ نمایش — همهٔ نام‌های theme که رابط صدا می‌زند موجود باشند
# Version: 1.28.3
# -------------------------------------------------------------------
"""تست یکپارچگی theme ↔ رابط گرافیکی (v1.28.1 — رفع AttributeError واقعی).

**چرا این فایل ساخته شد؟** در v1.27.0 کد رابط (`printer_app.py` و `login.py`)
تابع `theme.entry_widget_kwargs(...)` را صدا می‌زد ولی این تابع در `theme.py`
ساخته نشده بود. هیچ تستی فایل رابط را «از نظر نام‌های استفاده‌شده» بازرسی
نمی‌کرد، پس ۱۴۷ تست سبز بودند و برنامه در ویندوز با `AttributeError` کرش کرد.

این فایل همان شکاف را می‌بندد، بدون نیاز به tkinter:
  ۱) هر `theme.NAME` که در فایل‌های رابط استفاده شده باید در theme موجود باشد.
  ۲) هر تابعی که رابط صدا می‌زند واقعاً تابع باشد و آرگومان‌هایش با فراخوانی جور باشد.
  ۳) خروجی `entry_widget_kwargs` کلیدهای تکراری با آرگومان‌های صریح ویجت نسازد
     (وگرنه tkinter خطای «multiple values for keyword argument» می‌دهد).
"""
import ast
import inspect
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402
import theme  # noqa: E402
from helpers import CODE_DIR  # noqa: E402

UI_MODULES = ("printer_app.py", "login.py")
# ماژول‌هایی که در تست (بدون tkinter) هم باید سالم import شوند
LOGIC_MODULES = ("app_core.py", "printing.py", "storage.py", "watcher.py",
                 "fonts.py", "auth.py", "parser.py", "templates_text.py",
                 "config.py")


def _theme_attrs_used(path):
    """همهٔ `theme.X` های استفاده‌شده در یک فایل، به‌همراه شمارهٔ خط."""
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    found = {}
    for node in ast.walk(ast.parse(src)):
        if (isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "theme"):
            found.setdefault(node.attr, []).append(node.lineno)
    return found


class TestThemeApiUsedByUi(unittest.TestCase):
    """قاعدهٔ طلایی: رابط فقط از API موجود در theme استفاده کند."""

    def test_every_theme_name_used_by_ui_exists(self):
        """هیچ `theme.NAME` استفاده‌شده‌ای نباید در theme.py غایب باشد."""
        missing = []
        for name in UI_MODULES:
            used = _theme_attrs_used(os.path.join(CODE_DIR, name))
            for attr, lines in used.items():
                if not hasattr(theme, attr):
                    missing.append(f"{name}:{lines} → theme.{attr}")
        self.assertEqual(missing, [],
                         "نام‌های غایب در theme.py:\n" + "\n".join(missing))

    def test_every_theme_callable_is_callable(self):
        """هر چیزی که رابط مثل تابع صدا می‌زند باید واقعاً تابع باشد."""
        bad = []
        for name in UI_MODULES:
            path = os.path.join(CODE_DIR, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for node in ast.walk(ast.parse(src)):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "theme"):
                    continue
                attr = node.func.attr
                if not hasattr(theme, attr) or not callable(getattr(theme, attr)):
                    bad.append(f"{name}:{node.lineno} → theme.{attr}()")
        self.assertEqual(bad, [], "فراخوانی ناموجود/غیرقابل فراخوانی:\n" + "\n".join(bad))

    def test_entry_widget_kwargs_signature_matches_call_sites(self):
        """`entry_widget_kwargs` باید با نحوهٔ فراخوانی رابط جور باشد."""
        self.assertTrue(hasattr(theme, "entry_widget_kwargs"),
                        "theme.entry_widget_kwargs وجود ندارد (کرش v1.27.0)")
        func = theme.entry_widget_kwargs
        self.assertTrue(callable(func))
        sig = inspect.signature(func)
        # رابط همیشه یک پالت می‌فرستد: entry_widget_kwargs(_P)
        params = [p for p in sig.parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        self.assertGreaterEqual(len(params), 1,
                                "entry_widget_kwargs باید حداقل یک پارامتر (پالت) بگیرد")


class TestEntryWidgetKwargsBehaviour(unittest.TestCase):
    """خروجی entry_widget_kwargs باید واقعاً قابل‌استفاده در tk.Entry/tk.Text باشد."""

    def setUp(self):
        self.p = theme.current()
        self.kwargs = theme.entry_widget_kwargs(self.p)

    def test_returns_dict(self):
        self.assertIsInstance(self.kwargs, dict)
        self.assertTrue(self.kwargs, "نباید خالی باشد")

    def test_colors_come_from_palette(self):
        """رنگ‌ها باید از پالت بیایند، نه مقدار دستیِ تکرارشده."""
        self.assertEqual(self.kwargs.get("bg"), self.p["FIELD"])
        self.assertEqual(self.kwargs.get("fg"), self.p["TEXT"])
        self.assertEqual(self.kwargs.get("insertbackground"), self.p["TEXT"])
        self.assertEqual(self.kwargs.get("selectbackground"), self.p["ACCENT_DEEP"])

    def test_has_no_relief_border_of_native_widgets(self):
        """کادر سفید/فرورفتگی پیش‌فرض ویندوز باید صفر شود."""
        self.assertEqual(self.kwargs.get("relief"), "flat")
        self.assertEqual(self.kwargs.get("bd"), 0)
        self.assertEqual(self.kwargs.get("highlightthickness"), 1)
        self.assertEqual(self.kwargs.get("highlightbackground"), self.p["BORDER"])
        self.assertEqual(self.kwargs.get("highlightcolor"), self.p["ACCENT"])

    def test_no_duplicate_with_explicit_widget_arguments(self):
        """آرگومان‌های صریح ویجت‌های رابط نباید با خروجی این تابع تکرار شوند."""
        reserved = set(self.kwargs)
        duplicates = []
        for name in UI_MODULES:
            path = os.path.join(CODE_DIR, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for node in ast.walk(ast.parse(src)):
                if not isinstance(node, ast.Call):
                    continue
                unpacked_theme = any(
                    kw.arg is None and "entry_widget_kwargs" in ast.dump(kw.value)
                    for kw in node.keywords)
                if not unpacked_theme:
                    continue
                explicit = {kw.arg for kw in node.keywords if kw.arg}
                clash = explicit & reserved
                if clash:
                    duplicates.append(f"{name}:{node.lineno} → {sorted(clash)}")
        self.assertEqual(duplicates, [],
                         "کلید تکراری (خطای multiple values):\n" + "\n".join(duplicates))

    def test_works_with_every_theme(self):
        """برای هر ۵ تم باید خروجی درست باشد (رنگ‌ها Hex معتبر)."""
        for name in theme.theme_names():
            kwargs = theme.entry_widget_kwargs(theme.THEMES[name])
            for key in ("bg", "fg", "insertbackground", "selectbackground",
                        "highlightbackground", "highlightcolor"):
                self.assertRegex(str(kwargs[key]), r"^#[0-9a-f]{6}$",
                                 f"{name}.{key} = {kwargs[key]!r}")

    def test_accepts_no_argument(self):
        """فراخوانی بدون پالت هم باید کار کند (پیش‌فرض = تم فعلی)."""
        kwargs = theme.entry_widget_kwargs()
        self.assertEqual(kwargs["bg"], theme.current()["FIELD"])


class TestInstantThemeApply(unittest.TestCase):
    """تم باید همان لحظهٔ ذخیره اعمال شود — نه با بستن و باز کردن برنامه."""

    def test_restyle_changes_widget_colors(self):
        """رنگ ویجت‌ها با پالت تازه عوض می‌شود."""
        tkinter = helpers.install_fake_tkinter()
        old = theme.THEMES["teal"]
        new = theme.THEMES["violet"]
        theme.WATCHED_PALETTE["palette"] = old
        parent = tkinter.Frame(master=None, bg=old["CARD"])
        child = tkinter.Label(master=parent, bg=old["CARD"], fg=old["TEXT"])
        parent._children = [child]
        parent.winfo_children = lambda: getattr(parent, "_children", [])
        changed = theme.restyle_widget_tree(parent, new)
        self.assertGreater(changed, 0, "هیچ رنگی عوض نشد")
        self.assertEqual(child._store["bg"], new["CARD"])
        self.assertEqual(child._store["fg"], new["TEXT"])

    def test_restyle_leaves_unknown_colors_alone(self):
        """ویجتی با رنگ سفارشی (مثل صفحهٔ سفید پیش‌نمایش) نباید عوض شود."""
        tkinter = helpers.install_fake_tkinter()
        theme.WATCHED_PALETTE["palette"] = theme.THEMES["teal"]
        white = tkinter.Frame(master=None, bg="#ffffff")
        white.winfo_children = lambda: []
        theme.restyle_widget_tree(white, theme.THEMES["violet"])
        self.assertEqual(white._store["bg"], "#ffffff")

    def test_all_five_themes_visibly_differ(self):
        """هر ۵ تم باید حداقل در یک رنگ اصلی با هم فرق کنند (نه اینکه یکی باشند)."""
        accents = {n: theme.THEMES[n]["ACCENT"] for n in theme.theme_names()}
        # teal و black لهجهٔ یکسان دارند ولی BG متفاوت
        bgs = {n: theme.THEMES[n]["BG"] for n in theme.theme_names()}
        signatures = {(accents[n], bgs[n]) for n in theme.theme_names()}
        self.assertGreaterEqual(len(signatures), 4,
                                f"تم‌ها از هم قابل تشخیص نیستند: {signatures}")
        self.assertNotEqual(theme.THEMES["teal"]["ACCENT"],
                            theme.THEMES["violet"]["ACCENT"])
        self.assertNotEqual(theme.THEMES["teal"]["BG"], theme.THEMES["black"]["BG"])


class TestLogicModulesImportable(unittest.TestCase):
    """فایل‌های منطقی باید بدون tkinter import شوند — مسیر کرش آینده بسته شود."""

    def test_logic_modules_import_without_error(self):
        """هر ماژول منطقی جداگانه import و از کش پاک شود (شبیه اجرای واقعی برنامه)."""
        for name in LOGIC_MODULES:
            module = name[:-3]
            sys.modules.pop(module, None)
            try:
                __import__(module)
            except Exception as exc:  # noqa: BLE001 — پیام خطای واقعی مهم است
                self.fail(f"{name} import نشد: {type(exc).__name__}: {exc}")

    def test_all_theme_attrs_used_by_logic_exist(self):
        missing = []
        for name in LOGIC_MODULES:
            path = os.path.join(CODE_DIR, name)
            if not os.path.exists(path):
                continue
            for attr, lines in _theme_attrs_used(path).items():
                if not hasattr(theme, attr):
                    missing.append(f"{name}:{lines} → theme.{attr}")
        self.assertEqual(missing, [],
                         "نام‌های غایب theme در ماژول‌های منطقی:\n" + "\n".join(missing))


if __name__ == "__main__":
    unittest.main(verbosity=2)
