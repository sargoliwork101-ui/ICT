# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تم و پالت رنگ — منبع واحد رنگ‌ها برای همهٔ پنجره‌ها (tema)
# Version: 1.27.0
# -------------------------------------------------------------------
"""منبع واحد رنگ برنامه (قانون ۴ — ماژولار).

چرا این ماژول؟ رنگ‌ها قبلاً پراکنده در چند فایل با کدهای دستی تکرار
می‌شدند و قابل اصلاح یکجا نبودند. حالا:

- چند تم تاریک آماده (فیروزه‌ای / بنفش / کهربایی / آبی / مشکی خالص).
- انتخاب کاربر در `theme.json` کنار دیتابیس ذخیره می‌شود.
- `configure_ttk` استایل‌های ttk (Notebook/Combobox/Treeview/…) را تیره می‌کند
  تا هیچ بخش سفیدِ پیش‌فرض ویندوز باقی نماند.
- `init_window` نوار عنوان ویندوز را هم تیره می‌کند (Windows 10/11، بهترین تلاش).

همهٔ رنگ‌ها hex شش‌رقمی و کنتراست متن‌ها با پس‌زمینهٔ واقعی‌شان
توسط `Printer/Tester/test_theme.py` کنترل می‌شود (WCAG AA).
"""
import json
import os
import re
import sys
import tempfile

WHITE = "#ffffff"
BLACK = "#000000"

# -------------------------------------------------------------------
# پایه‌های خنثی (بنفش‌قرمز نیستند؛ کمی آبی برای حرفه‌ای‌بودن)
# -------------------------------------------------------------------
_DARK_BASE = {
    "BG": "#0c0f13",          # پس‌زمینهٔ پنجره
    "SURFACE": "#171b22",     # نوار وضعیت / سطوح میانی
    "CARD": "#1e242c",        # کارت و LabelFrame
    "FIELD": "#2b333d",       # فیلد ورودی / Text
    "BUTTON": "#333c47",      # دکمهٔ خنثی
    "BUTTON_HOVER": "#3f4957",
    "BORDER": "#4a5564",      # کادر فیلدها
    "SEPARATOR": "#262d36",   # جداکنندهٔ نازک
    "TEXT": "#eef1f5",
    "MUTED": "#9ba5b1",
    "WARN": "#fbbf24",
    "ERROR": "#f87171",
    "OK": "#34d399",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#161a21",
    "CANVAS": "#0d1014",      # اطراف صفحهٔ سفید پیش‌نمایش
}

_BLACK_BASE = {
    "BG": "#000000",
    "SURFACE": "#0b0e12",
    "CARD": "#161b22",
    "FIELD": "#252c35",
    "BUTTON": "#272e37",
    "BUTTON_HOVER": "#333b46",
    "BORDER": "#3f4855",
    "SEPARATOR": "#1a1f26",
    "TEXT": "#eef1f5",
    "MUTED": "#98a2ae",
    "WARN": "#fcd34d",
    "ERROR": "#fca5a5",
    "OK": "#4ade80",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#0a0c0f",
    "CANVAS": "#000000",
}

# -------------------------------------------------------------------
# لهجه‌ها (Accent) — هر لهجه یک خانوادهٔ کامل و کنتراست‌سنجیده دارد
# -------------------------------------------------------------------
_ACCENTS = {
    "teal": {
        "label_fa": "فیروزه‌ای",
        "ACCENT": "#2dd4bf",          # رنگ لهجه (متن لهجه روی کارت)
        "ACCENT_HOVER": "#5eead4",
        "ON_ACCENT": "#052e2b",       # متن روی دکمهٔ لهجه‌ای
        "ACCENT_DEEP": "#0f766e",     # دکمهٔ اصلی با متن سفید
        "ACCENT_DEEP_HOVER": "#115e59",
        "BANNER": "#0b2b28",
        "BANNER_SUB": "#99f6e4",
        "BANNER_BTN": "#123f3a",
        "BANNER_BTN_HOVER": "#17514a",
        "BANNER_BTN_FG": "#eafffb",
        "TITLE_BAND": "#2dd4bf",
        "BANNER_INK": "#052e2b",
        "SAVE_BTN": "#0f766e",
        "SAVE_BTN_HOVER": "#115e59",
    },
    "violet": {
        "label_fa": "بنفش",
        "ACCENT": "#a78bfa",
        "ACCENT_HOVER": "#c4b5fd",
        "ON_ACCENT": "#1e1338",
        "ACCENT_DEEP": "#6d28d9",
        "ACCENT_DEEP_HOVER": "#5b21b6",
        "BANNER": "#1c1630",
        "BANNER_SUB": "#ddd6fe",
        "BANNER_BTN": "#2d2450",
        "BANNER_BTN_HOVER": "#3b3066",
        "BANNER_BTN_FG": "#f3eeff",
        "TITLE_BAND": "#a78bfa",
        "BANNER_INK": "#170f2b",
        "SAVE_BTN": "#6d28d9",
        "SAVE_BTN_HOVER": "#5b21b6",
    },
    "amber": {
        "label_fa": "کهربایی",
        "ACCENT": "#fbbf24",
        "ACCENT_HOVER": "#fcd34d",
        "ON_ACCENT": "#2b1d02",
        "ACCENT_DEEP": "#b45309",
        "ACCENT_DEEP_HOVER": "#92400e",
        "BANNER": "#2a2110",
        "BANNER_SUB": "#fde68a",
        "BANNER_BTN": "#453617",
        "BANNER_BTN_HOVER": "#57451d",
        "BANNER_BTN_FG": "#fff7e0",
        "TITLE_BAND": "#fbbf24",
        "BANNER_INK": "#2b1d02",
        "SAVE_BTN": "#b45309",
        "SAVE_BTN_HOVER": "#92400e",
    },
    "sky": {
        "label_fa": "آبی آسمانی",
        "ACCENT": "#7dd3fc",
        "ACCENT_HOVER": "#bae6fd",
        "ON_ACCENT": "#062a3d",
        "ACCENT_DEEP": "#0369a1",
        "ACCENT_DEEP_HOVER": "#075985",
        "BANNER": "#0b2536",
        "BANNER_SUB": "#bae6fd",
        "BANNER_BTN": "#12374f",
        "BANNER_BTN_HOVER": "#17455f",
        "BANNER_BTN_FG": "#eaf6ff",
        "TITLE_BAND": "#7dd3fc",
        "BANNER_INK": "#062a3d",
        "SAVE_BTN": "#0369a1",
        "SAVE_BTN_HOVER": "#075985",
    },
}

DEFAULT_THEME = "teal"

#: تعریف تم‌های قابل انتخاب — کلید = شناسهٔ انگلیسی، مقدار = (پایه، لهجه، برچسب فارسی)
THEME_DEFS = {
    "teal": (_DARK_BASE, "teal", "فیروزه‌ای"),
    "violet": (_DARK_BASE, "violet", "بنفش"),
    "amber": (_DARK_BASE, "amber", "کهربایی"),
    "sky": (_DARK_BASE, "sky", "آبی آسمانی"),
    "black": (_BLACK_BASE, "teal", "مشکی خالص"),
}


# -------------------------------------------------------------------
# ابزار رنگ — خالص و قابل تست
# -------------------------------------------------------------------
def normalize_hex(color):
    """هر قالب رنگ hex («#abc» یا «abcdef») را به «#aabbcc» کوچک تبدیل می‌کند.

    مقدار نامعتبر → ValueError با پیام فارسی (به‌جای رنگ بی‌صدا).
    """
    text = str(color or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError(f"رنگ «{color}» یک مقدار hex معتبر نیست")
    return "#" + text.lower()


def _channels(color):
    h = normalize_hex(color)[1:]
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _to_hex(r, g, b):
    clamp = lambda v: max(0, min(255, int(round(v))))  # noqa: E731
    return f"#{clamp(r):02x}{clamp(g):02x}{clamp(b):02x}"


def relative_luminance(color):
    r, g, b = (c / 255 for c in _channels(color))
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast_ratio(color_a, color_b):
    """نسبت کنتراست WCAG بین دو رنگ (۱ تا ۲۱) — عدد بزرگ‌تر = خواناتر."""
    la, lb = relative_luminance(color_a), relative_luminance(color_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def shade(base, level):
    """نسخهٔ روشن/تیرهٔ یک رنگ: level منفی = تیره‌تر، مثبت = روشن‌تر (چند هزارم).

    مثال: shade('#2dd4bf', -1000) ۲۵٪ تیره‌تر؛ shade('#2dd4bf', 3000) ۷۵٪ روشن‌تر.
    """
    level = max(-3900, min(3900, int(level)))
    t = abs(level) / 4000.0
    r, g, b = _channels(base)
    if level < 0:
        return _to_hex(r * (1 - t), g * (1 - t), b * (1 - t))
    return _to_hex(r + (255 - r) * t, g + (255 - g) * t, b + (255 - b) * t)


# -------------------------------------------------------------------
# ساخت پالت نهایی هر تم
# -------------------------------------------------------------------
def build_palette(base, accent_name, theme_name=None):
    """ترکیب پایهٔ خنثی + لهجه → دیکشنری کامل رنگ‌های تم.

    NAME = شناسهٔ تم (کلید THEMES) — نه نام لهجه؛ چون تم «مشکی» هم لهجهٔ فیروزه‌ای دارد.
    """
    accent = _ACCENTS[accent_name]
    palette = dict(base)
    palette.update(accent)
    palette["WHITE"] = WHITE
    palette["BLACK"] = BLACK
    palette["NAME"] = theme_name or accent_name
    palette["ACCENT_NAME"] = accent_name
    return palette


THEMES = {name: build_palette(base, accent, name)
          for name, (base, accent, _label) in THEME_DEFS.items()}


def _normalize_palette(palette):
    """همهٔ مقادیر رنگی یک پالت با normalize_hex یک‌دست می‌شوند (تست‌پذیر)."""
    return {key: (normalize_hex(value) if isinstance(value, str) and
                  re.fullmatch(r"#?[0-9a-fA-F]{3,6}", value) and key not in ("NAME", "label_fa")
                  else value)
            for key, value in palette.items()}


THEMES = {name: _normalize_palette(palette) for name, palette in THEMES.items()}


def theme_names():
    """شناسه‌های تم‌ها به ترتیب نمایش در تنظیمات."""
    return list(THEME_DEFS.keys())


def theme_label(name):
    """برچسب فارسی تم برای نمایش به کاربر."""
    return THEME_DEFS.get(name, (None, None, name))[2]


# -------------------------------------------------------------------
# خواندن/نوشتن انتخاب کاربر (theme.json کنار دیتابیس)
# -------------------------------------------------------------------
def _data_dir():
    try:
        import config
        return config.APP_DATA_DIR
    except Exception:
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ICTPrinter")


def settings_path():
    """مسیر فایل تنظیم تم (کنار دیتابیس برنامه)."""
    return os.path.join(_data_dir(), "theme.json")


def load_saved_name():
    """نام تم ذخیره‌شده را برمی‌گرداند (فایل نبود/خراب → پیش‌فرض)."""
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        name = str((data or {}).get("theme", ""))
        return name if name in THEMES else DEFAULT_THEME
    except (OSError, ValueError):
        return DEFAULT_THEME


def save_name(name):
    """تم انتخاب‌شده را اتمیک ذخیره می‌کند (نوشتن موقت + replace)."""
    if name not in THEMES:
        raise ValueError(f"تم «{name}» شناخته‌شده نیست")
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".theme-", suffix=".json", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"theme": name}, fh, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    global _current_name_cache
    _current_name_cache = name


_current_name_cache = None


def _current_name():
    global _current_name_cache
    if _current_name_cache is None:
        _current_name_cache = load_saved_name()
    return _current_name_cache


def set_theme(name):
    """تم جاری را عوض و ذخیره می‌کند (اعمال کامل با بازکردن دوبارهٔ برنامه)."""
    save_name(name)
    return current(name)


def current(name=None):
    """پالت تم جاری (یا تم داده‌شده) — دیکشنری رنگ‌ها."""
    return THEMES[name or _current_name()]


def current_name():
    """شناسهٔ تم جاری (مثلاً «teal») — برای تیک‌زدن در تنظیمات."""
    return _current_name()


# -------------------------------------------------------------------
# اعمال بر رابط tkinter (tk/ttk) — بدون وابستگی به سایر ماژول‌های برنامه
# -------------------------------------------------------------------
def init_window(root, palette=None):
    """پیش‌فرض‌های سراسری پنجره: مکان‌نمای متنی روشن، هایلایت انتخاب، نوار عنوان تیره."""
    p = palette or current()
    root.configure(bg=p["BG"])
    root.option_add("*insertBackground", p["TEXT"])
    root.option_add("*selectBackground", p["ACCENT_DEEP"])
    root.option_add("*selectForeground", WHITE)
    root.option_add("*highlightColor", p["ACCENT"])
    root.option_add("*highlightBackground", p["BORDER"])
    root.option_add("*Background", p["CARD"])
    root.option_add("*Foreground", p["TEXT"])
    darken_window_frame(root)


def darken_window_frame(window):
    """نوار عنوان ویندوز (۱۰/۱۱) را تیره می‌کند — بهترین تلاش، بی‌خطر برای بقیهٔ سیستم‌ها."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 2004+)، 19 = نسخه‌های قدیمی‌تر
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
            if result == 0:
                return True
    except Exception:
        return False
    return False


def configure_ttk(style, palette=None):
    """استایل‌های ttk را با پالت هماهنگ می‌کند؛ هیچ تکهٔ سفید پیش‌فرض نمی‌ماند."""
    p = palette or current()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    font = ("Vazirmatn", 9)
    style.configure(".", background=p["CARD"], foreground=p["TEXT"],
                    fieldbackground=p["FIELD"], bordercolor=p["BORDER"],
                    lightcolor=p["CARD"], darkcolor=p["CARD"],
                    troughcolor=p["BG"], selectbackground=p["ACCENT_DEEP"],
                    selectforeground=WHITE, insertcolor=p["TEXT"], font=font)
    style.configure("TLabelframe", background=p["CARD"], bordercolor=p["BORDER"],
                    borderwidth=1, relief="solid", lightcolor=p["CARD"],
                    darkcolor=p["CARD"])
    style.configure("TLabelframe.Label", background=p["CARD"],
                    foreground=p["ACCENT"], font=("Vazirmatn", 9, "bold"))
    style.configure("TFrame", background=p["CARD"])
    style.configure("TButton", font=font, padding=5, background=p["BUTTON"],
                    foreground=p["TEXT"], bordercolor=p["BORDER"], relief="flat")
    style.map("TButton",
              background=[("pressed", p["BUTTON_HOVER"]), ("active", p["BUTTON_HOVER"])],
              foreground=[("disabled", p["MUTED"])])
    style.configure("TCombobox", padding=4, fieldbackground=p["FIELD"],
                    background=p["BUTTON"], foreground=p["TEXT"],
                    arrowcolor=p["MUTED"], bordercolor=p["BORDER"], relief="flat")
    style.map("TCombobox",
              fieldbackground=[("readonly", p["FIELD"])],
              foreground=[("readonly", p["TEXT"])],
              background=[("active", p["BUTTON_HOVER"])],
              arrowcolor=[("active", p["ACCENT"])])
    # Dropdown فهرست Combobox (پنجرهٔ Tk) — رنگ‌ها از option_add بالا نمی‌آید
    style.configure("TNotebook", background=p["CARD"], borderwidth=0,
                    lightcolor=p["CARD"], darkcolor=p["CARD"], bordercolor=p["BORDER"])
    style.configure("TNotebook.Tab", background=p["SURFACE"], foreground=p["MUTED"],
                    padding=(16, 7), font=("Vazirmatn", 9, "bold"),
                    bordercolor=p["BORDER"], lightcolor=p["CARD"], darkcolor=p["CARD"])
    style.map("TNotebook.Tab",
              background=[("selected", p["CARD"]), ("active", p["BUTTON"])],
              foreground=[("selected", p["ACCENT"]), ("active", p["TEXT"])])
    style.configure("Treeview", rowheight=26, font=font, background=p["CARD"],
                    fieldbackground=p["CARD"], foreground=p["TEXT"],
                    bordercolor=p["BORDER"], lightcolor=p["CARD"], darkcolor=p["CARD"])
    style.map("Treeview", background=[("selected", p["ACCENT_DEEP"])],
              foreground=[("selected", WHITE)])
    style.configure("Treeview.Heading", font=("Vazirmatn", 9, "bold"),
                    background=p["SURFACE"], foreground=p["TEXT"],
                    relief="flat", bordercolor=p["BORDER"])
    style.map("Treeview.Heading", background=[("active", p["BUTTON"])])
    style.configure("TScrollbar", background=p["BUTTON"], troughcolor=p["BG"],
                    bordercolor=p["BG"], arrowcolor=p["MUTED"], relief="flat")
    style.map("TScrollbar", background=[("active", p["BUTTON_HOVER"])])
    style.configure("TSeparator", background=p["SEPARATOR"])
    style.configure("TCheckbutton", background=p["CARD"], foreground=p["TEXT"],
                    font=("Vazirmatn", 10), indicatorcolor=p["FIELD"],
                    indicatormargin=4)
    style.configure("Dark.TCheckbutton", background=p["CARD"], foreground=p["TEXT"],
                    font=("Vazirmatn", 10), indicatorcolor=p["FIELD"],
                    padding=3, focuscolor=p["CARD"])
    style.map("Dark.TCheckbutton",
              background=[("active", p["CARD"])],
              foreground=[("active", p["TEXT"]), ("disabled", p["MUTED"])],
              indicatorcolor=[("selected", p["ACCENT_DEEP"]),
                              ("active", p["BUTTON"])])
    style.configure("Dark.TRadiobutton", background=p["CARD"], foreground=p["TEXT"],
                    font=("Vazirmatn", 9), indicatorcolor=p["FIELD"], padding=3,
                    focuscolor=p["CARD"])
    style.map("Dark.TRadiobutton",
              background=[("active", p["CARD"])],
              foreground=[("active", p["TEXT"])],
              indicatorcolor=[("selected", p["ACCENT_DEEP"]),
                              ("active", p["BUTTON"])])
    style.map("TCheckbutton",
              background=[("active", p["CARD"])],
              foreground=[("active", p["TEXT"])],
              indicatorcolor=[("selected", p["ACCENT"]),
                              ("active", p["BUTTON_HOVER"])])
    style.configure("TRadiobutton", background=p["CARD"], foreground=p["TEXT"],
                    font=("Vazirmatn", 9), indicatorcolor=p["FIELD"])
    style.map("TRadiobutton",
              background=[("active", p["CARD"])],
              indicatorcolor=[("selected", p["ACCENT"])])


def flat_button(style_kind="neutral", palette=None):
    """رنگ سه‌گانهٔ (پس‌زمینه، متن، هاور) برای دکمه‌های tk — ظاهر یک‌دست.

    kind ها: neutral | ghost | accent | muted | save | danger | link
    """
    p = palette or current()
    kinds = {
        "neutral": (p["BUTTON"], p["TEXT"], p["BUTTON_HOVER"]),
        "ghost": (p["BANNER_BTN"], p["BANNER_BTN_FG"], p["BANNER_BTN_HOVER"]),
        "accent": (p["ACCENT_DEEP"], WHITE, p["ACCENT_DEEP_HOVER"]),
        "muted": (p["SURFACE"], p["MUTED"], p["BUTTON"]),
        "save": (p["SAVE_BTN"], WHITE, p["SAVE_BTN_HOVER"]),
        "danger": (p["DANGER_BTN"], WHITE, p["DANGER_BTN_HOVER"]),
        "link": (p["CARD"], p["MUTED"], p["CARD"]),
    }
    return kinds.get(style_kind, kinds["neutral"])
