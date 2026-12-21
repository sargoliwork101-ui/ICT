# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تم و پالت رنگ — منبع واحد رنگ‌ها برای همهٔ پنجره‌ها (tema)
# Version: 1.48.0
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
# پایه‌های تیره — هر تم «رنگ‌مایهٔ» پس‌زمینهٔ خودش را دارد تا عوض‌کردن تم
# واقعاً دیده شود (قبلاً teal/violet/amber/sky پس‌زمینهٔ یکسان داشتند و کاربر
# حس می‌کرد «تم اعمال نمی‌شود»). همهٔ جفت‌های متن کنتراست WCAG AA دارند.
_DARK_BASE = {          # فیروزه‌ای — خنثیِ سرد (تم پیش‌فرض)
    "BG": "#0c0f13",
    "SURFACE": "#171b22",
    "CARD": "#1e242c",
    "FIELD": "#2b333d",
    "BUTTON": "#333c47",
    "BUTTON_HOVER": "#3f4957",
    "BORDER": "#4a5564",
    "SEPARATOR": "#262d36",
    "TEXT": "#eef1f5",
    "MUTED": "#9ba5b1",
    "WARN": "#fbbf24",
    "ERROR": "#f87171",
    "OK": "#34d399",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#161a21",
    "CANVAS": "#0d1014",
}

_VIOLET_BASE = {        # بنفش — پس‌زمینهٔ بنفش‌مایل
    "BG": "#0d0b12",
    "SURFACE": "#1d1929",
    "CARD": "#272136",
    "FIELD": "#362f4a",
    "BUTTON": "#403757",
    "BUTTON_HOVER": "#4d4368",
    "BORDER": "#5f5579",
    "SEPARATOR": "#2d2740",
    "TEXT": "#f0edf7",
    "MUTED": "#a6a0b8",
    "WARN": "#fbbf24",
    "ERROR": "#f87171",
    "OK": "#34d399",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#181521",
    "CANVAS": "#0e0c14",
}

_AMBER_BASE = {         # کهربایی — پس‌زمینهٔ گرم قهوه‌ای
    "BG": "#0f0c09",
    "SURFACE": "#221c16",
    "CARD": "#2c241c",
    "FIELD": "#3d3327",
    "BUTTON": "#473b2e",
    "BUTTON_HOVER": "#554738",
    "BORDER": "#6a5a49",
    "SEPARATOR": "#342c22",
    "TEXT": "#f7f1e8",
    "MUTED": "#b3a89a",
    "WARN": "#fcd34d",
    "ERROR": "#f87171",
    "OK": "#34d399",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#1c1712",
    "CANVAS": "#100d0a",
}

_SKY_BASE = {           # آبی آسمانی — پس‌زمینهٔ آبی سرد
    "BG": "#090d12",
    "SURFACE": "#18202b",
    "CARD": "#212b3a",
    "FIELD": "#2e3b4c",
    "BUTTON": "#364555",
    "BUTTON_HOVER": "#42536a",
    "BORDER": "#50667e",
    "SEPARATOR": "#252f3d",
    "TEXT": "#ecf3fa",
    "MUTED": "#9aabbd",
    "WARN": "#fbbf24",
    "ERROR": "#f87171",
    "OK": "#34d399",
    "DANGER_BTN": "#b91c1c",
    "DANGER_BTN_HOVER": "#991b1b",
    "STATUS_BAR": "#121821",
    "CANVAS": "#0a0e13",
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


# تم «شب نئونی» — برگردان توکن‌های CSS برنامهٔ ICT Analyzer به پالت چاپگر.
# منبع: Code/static/CSS/style.css →  :root{ --bg-main:#0b1120; --glass-panel:#1e293b;
# --primary:#00f2ff; --success:#00ff99; --danger:#ff0055; --warning:#ffcc00;
# --text-main:#f8fafc; --text-muted:#94a3b8; --radius:16px }
# یادداشت‌های لازم برای اینکه در Tk کنتراست AA هم حفظ شود:
#  • MUTED کمی روشن‌تر شد (#a9b6c6) چون روی FIELD تیرهٔ ما #94a3b8 به 4.0 نمی‌رسد.
#  • ERROR به #ff7095 روشن‌تر شد چون #ff0055 روی فیلد، متن خوانا نمی‌داد.
#  • BORDER از rgba(56,189,248,.3) روی پنل blend شد تا خط مویی نئونی بماند.
_ANALYZER_BASE = {
    "BG": "#0b1120",            # --bg-main
    "SURFACE": "#0f172a",       # نوار ابزار Analyzer: rgba(15,23,42,.95)
    "CARD": "#1e293b",          # --glass-panel
    "FIELD": "#26385a",         # فیلد ورودی — روشن‌تر از کارت تا «دیده شود»
    "BUTTON": "#1c3d66",        # دکمهٔ خنثای نئونی
    "BUTTON_HOVER": "#2d4b70",
    "BORDER": "#3f6482",        # حاشیهٔ نئونی (blend همان rgba سایان)
    "SEPARATOR": "#16202f",
    "TEXT": "#f8fafc",          # --text-main
    "MUTED": "#a9b6c6",         # --text-muted، کمی روشن‌تر برای AA
    "WARN": "#ffcc00",          # --warning
    "ERROR": "#ff7095",         # --danger، روشن‌ترشده برای خوانایی
    "OK": "#00ff99",            # --success
    "DANGER_BTN": "#c81e4a",
    "DANGER_BTN_HOVER": "#a3123a",
    "STATUS_BAR": "#070c16",
    "CANVAS": "#050a13",
}

# -------------------------------------------------------------------
# لهجه‌ها (Accent) — هر لهجه یک خانوادهٔ کامل و کنتراست‌سنجیده دارد
# -------------------------------------------------------------------
_ACCENTS = {
    "analyzer": {
        "label_fa": "شب نئونی",
        "ACCENT": "#00f2ff",           # --primary (سایان نئون)
        "ACCENT_HOVER": "#7bfaff",
        "ON_ACCENT": "#04222a",        # مشکیِ سایان‌مایل روی دکمهٔ نئونی
        "ACCENT_DEEP": "#0072ff",      # انتهای گرادیان .btn-primary
        "ACCENT_DEEP_HOVER": "#0060d6",
        "BANNER": "#0b1a2e",           # سربرگ: سرمه‌ای عمیق‌تر از پس‌زمینه
        "BANNER_SUB": "#9fe3f7",
        "BANNER_BTN": "#16324d",
        "BANNER_BTN_HOVER": "#1e4363",
        "BANNER_BTN_FG": "#e6f7ff",
        "TITLE_BAND": "#00f2ff",
        "BANNER_INK": "#04222a",
        "SAVE_BTN": "#0072ff",
        "SAVE_BTN_HOVER": "#0060d6",
    },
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

DEFAULT_THEME = "analyzer"

#: تعریف تم‌های قابل انتخاب — کلید = شناسهٔ انگلیسی، مقدار = (پایه، لهجه، برچسب فارسی)
THEME_DEFS = {
    "analyzer": (_ANALYZER_BASE, "analyzer", "شب نئونی"),
    "teal": (_DARK_BASE, "teal", "فیروزه‌ای"),
    "violet": (_VIOLET_BASE, "violet", "بنفش"),
    "amber": (_AMBER_BASE, "amber", "کهربایی"),
    "sky": (_SKY_BASE, "sky", "آبی آسمانی"),
    "black": (_BLACK_BASE, "teal", "مشکی خالص"),
}


# -------------------------------------------------------------------
# ابزار رنگ — خالص و قابل تست
# -------------------------------------------------------------------
import logging

logger = logging.getLogger(__name__)

def normalize_hex(color):
    """هر قالب رنگ hex («#abc» یا «abcdef») را به «#aabbcc» کوچک تبدیل می‌کند.

    مقدار نامعتبر ← ValueError با پیام فارسی (به‌جای رنگ بی‌صدا).
    """
    text = str(color or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError(f"رنگ «{color}» یک مقدار hex معتبر نیست")
    return "#" + text.lower()


# -------------------------------------------------------------------
# راست‌به‌چپ (RTL) — تنظیم جهت و پاک‌سازی متن برای نمایش درست فارسی
# -------------------------------------------------------------------
# چرا این بخش لازم است؟ ترتیب منطقی متن فارسی با ترتیب نمایشش یکی نیست؛
# مرورگر/ویندوز از الگوریتم Unicode BiDi استفاده می‌کند اما tkinter این کار را
# نمی‌کند. پس: متن‌های مختلط (فارسی + انگلیسی/عدد) باید قبل از نمایش
# «پاک‌سازی» شوند تا علائم و اعداد جای اشتباه نیفتند.

BIDI_MARKS = "\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
RLM = "\u200f"      # علامت راست‌به‌چپ — فقط جهت پاراگراف
LRM = "\u200e"      # علامت چپ‌به‌راست (در فهرست BIDI_MARKS استفاده می‌شود)
RLE = "\u202b"      # «شروع جزیرهٔ راست‌به‌چپ» — جهت گلیف‌ها را واقعاً عوض می‌کند
PDF = "\u202c"      # «پایان جزیرهٔ جهت»
LRI = "\u2066"      # isolate چپ‌به‌راست (برای مسیر/نام فایل)
PDI = "\u2069"      # پایان isolate

def strip_bidi(text):
    """حذف علامت‌های کنترلی جهت از متن (نورمال‌سازی قبل از بُرش/ذخیره)."""
    return "".join(ch for ch in str(text or "") if ch not in BIDI_MARKS)


def rtl(text):
    """متن فارسی را در یک «جزیرهٔ راست‌به‌چپ» می‌گذارد تا در ویجت LTR درست دیده شود.

    چرا RLM کافی نیست؟ RLM فقط جهت *پاراگراف* را می‌گوید؛ tkinter (که موتور
    دوجهته ندارد) با آن نقطه را جابه‌جا نمی‌کند. توالی **RLE … PDF** کل متن را
    در یک گسترهٔ راست‌به‌چپ می‌گذارد و نقطهٔ پایان جمله را سمت چپ می‌آورد —
    همان چیزی که صاحب پروژه خواست: «نقطه و دو نقطه نیفتد پشت متن».

    خروجی: RLE + متن + PDF؛ متن خالی/غیرفارسی دست‌نخورده (بدون علامت).
    """
    clean = strip_bidi(text)
    if not re.search(r"[\u0600-\u06FF]", clean):
        return clean
    return RLE + clean + PDF


def ltr_locked(text):
    """قطعهٔ لاتین (مسیر/نام فایل) را در «جزیرهٔ چپ‌به‌راست» می‌گذارد.

    از LRE…PDF استفاده می‌کنیم (نه LRI/PDI) چون پشتیبانی گسترده‌تری دارد و
    ویندوز/Tk ۸٫۶ آن را کامل می‌فهمد.
    """
    return "\u202a" + str(text) + "\u202c"


# «قطعهٔ لاتینِ حساس»: مسیر، نام فایل یا آدرس — چیزهایی که اگر جهتشان در جملهٔ
# فارسی گم شود، کاربر مسیر را اشتباه می‌خواند. اعداد ساده و کلمه‌های تک‌حرفی نیاز ندارند.
_LTR_CHUNK = re.compile(
    r"(?<![A-Za-z0-9])"
    r"[A-Za-z0-9][A-Za-z0-9_.\-/\\:()\[\] ]*"
    r"(?:[/\\._][A-Za-z0-9_.\-/\\:()\[\] ]*)+"
    r"(?![A-Za-z0-9])")


def wrap_ltr_runs(text):
    """در متن فارسی، مسیر/نام فایل (نه هر کلمهٔ لاتین) را با isolate می‌بندد.

    فقط بخش‌هایی که جداکنندهٔ مسیر یا پسوند فایل دارند بسته می‌شوند؛ اعداد و
    کلمه‌های کوتاه لاتین دست‌نخورده می‌مانند تا جمله شلوغ نشود.
    """
    clean = strip_bidi(text)
    if not re.search(r"[\u0600-\u06FF]", clean):
        return clean
    out, last = [], 0
    for match in _LTR_CHUNK.finditer(clean):
        chunk = match.group(0).strip()
        start = match.start() + (len(match.group(0)) - len(match.group(0).lstrip()))
        out.append(clean[last:start])
        out.append(ltr_locked(chunk))
        last = start + len(chunk)
    out.append(clean[last:])
    return "".join(out)


def fix_fa_range(text):
    """بازهٔ فارسیِ وارونه (عدد بزرگ‌تر پیش از کوچک‌تر) را به ترتیب منطقی برمی‌گرداند.

    فقط وقتی دو عدد فارسی با «تا/—/-» جدا شده و اولی بزرگ‌تر است.
    """
    def _num(t):
        return int(t.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))

    def repl(match):
        a, b = match.group(1), match.group(2)
        try:
            if _num(a) > _num(b):
                return f"{b} تا {a}"
        except ValueError:
            pass
        return match.group(0)

    return re.sub(r"([۰-۹]+)\s*تا\s*([۰-۹]+)", repl, str(text or ""))


def display(text):
    """آماده‌سازی متن برای نمایش: پاک‌سازی جهت + شروع RTL + اصلاح بازهٔ فارسی."""
    return rtl(fix_fa_range(text))


def ui(text):
    """آماده‌سازی کامل یک متن رابط کاربری (فارسی + نام فایل/عدد لاتین).

    ترتیب کار: پاک‌سازی علامت‌های سرگردان ← اصلاح بازهٔ فارسی ← ایزوله‌کردن
    قسمت‌های لاتین ← علامت RTL در ابتدا. همهٔ متن‌های وضعیت/پیام از این‌جا بگذرند
    تا یک قاعده در کل برنامه حاکم باشد.
    """
    clean = fix_fa_range(strip_bidi(text))
    wrapped = wrap_ltr_runs(clean)
    # این‌جا دیگر strip نمی‌کنیم؛ وگرنه isolateهای تازه‌ساخته پاک می‌شدند
    if re.search(r"[\u0600-\u06FF]", wrapped):
        return RLE + wrapped + PDF
    return wrapped


def watch_texts(widget_class, *attribute_names):
    """سازندهٔ یک کلاس ویجت را می‌پیچد تا متن فارسی خودکار RLM بگیرد.

    چرا این‌جا و نه در ۴۰ جای دیگر؟ صاحب پروژه گفت «همهٔ متن‌ها یک‌جا جمع شوند».
    این تابع همان نقطه است: یک‌بار برای هر نوع ویجت نصب می‌شود و از آن پس **هر**
    متن فارسی — هر جا نوشته شود، حتی بعداً — درست راست‌به‌چپ دیده می‌شود.
    بدون این، علامت‌های خنثی (. : ؟ !) به سمت راست می‌پرند.

    امن است: فقط «text» و «label» را اصلاح می‌کند و اگر کلاس عجیب بود، کاری نمی‌کند.
    """
    original = getattr(widget_class, "__init__", None)
    if original is None or getattr(original, "_rtl_wrapped", False):
        return widget_class

    def __init__(self, *args, **kwargs):
        for name in attribute_names:
            value = kwargs.get(name)
            if isinstance(value, str) and value and not value.startswith((RLM, RLE)):
                if re.search(r"[\u0600-\u06FF]", value):
                    kwargs[name] = RLE + value + PDF
        original(self, *args, **kwargs)

    __init__._rtl_wrapped = True
    widget_class.__init__ = __init__
    return widget_class


def install_rtl_texts(tk_module=None, ttk_module=None):
    """قاعدهٔ مرکزی RTL را روی همهٔ ویجت‌های متنی نصب می‌کند (یک‌بار در شروع برنامه).

    خروجی: تعداد کلاس‌های پوشش‌داده‌شده (برای تست/گزارش).
    """
    if tk_module is None:
        import tkinter as tk_module
    wrapped = 0
    targets = (
        ("Label", ("text",)),
        ("Button", ("text",)),
        ("Checkbutton", ("text",)),
        ("Radiobutton", ("text",)),
        ("LabelFrame", ("text",)),
        ("Message", ("text",)),
        ("Toplevel", ("title",)),
    )
    for class_name, attrs in targets:
        widget_class = getattr(tk_module, class_name, None)
        if widget_class is not None:
            watch_texts(widget_class, *attrs)
            wrapped += 1
    if ttk_module is not None:
        for class_name in ("Label", "Button", "Checkbutton", "Radiobutton",
                           "LabelFrame", "Notebook"):
            widget_class = getattr(ttk_module, class_name, None)
            if widget_class is not None:
                watch_texts(widget_class, "text")
                wrapped += 1
    return wrapped


def rtl_text(widget, justify="right", tag="rtl"):
    """راست‌چین‌کردن محتوای یک tk.Text — چون Text گزینهٔ justify ندارد.

    چرا این‌طور؟ در Tk فقط «tag» می‌تواند چیدمان متن را عوض کند. این تابع:
      ۱) یک تگ با چیدمان دلخواه می‌سازد،
      ۲) آن را روی همهٔ متن موجود اعمال می‌کند،
      ۳) با هر تایپ تازه دوباره اعمال می‌کند (متن تازه‌تایپ‌شده هم راست‌چین شود).

    برای فهرست‌های لاتین (مثل فرم‌های درایور) با justify="left" صدا بزنید.
    """
    try:
        widget.tag_configure(tag, justify=justify)
        widget.tag_add(tag, "1.0", "end")

        def _reapply(_event=None):
            widget.tag_add(tag, "1.0", "end")

        widget.bind("<KeyRelease>", _reapply, add="+")
        widget.bind("<<Paste>>", _reapply, add="+")
    except Exception:
        # ویجت جعلی/غیرمنتظره — ظاهر برنامه نباید به‌خاطر تزئین بشکند
        pass
    return widget


def _channels(color):
    h = normalize_hex(color)[1:]
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _to_hex(r, g, b):
    clamp = lambda v: max(0, min(255, int(round(v))))  # noqa: E731
    return f"#{clamp(r):02x}{clamp(g):02x}{clamp(b):02x}"



# -------------------------------------------------------------------
# گرادیان — آن بخشی از زیبایی «وب» که در Tk نیتیو نیست
# -------------------------------------------------------------------
# ICT Analyzer از گرادیان نئونی استفاده می‌کند (دکمهٔ اصلی و سربرگ). Tk نه گرادیان
# دارد و نه گوشهٔ گرد؛ ولی روی یک بوم می‌شود نوار باریک گرادیانی کشید. این دو تابع
# خالص‌اند (بدون tkinter) تا در تست‌ها سنجیده شوند و هر پنجره‌ای که خواست استفاده کند.


def _hex_to_rgb(color):
    value = normalize_hex(color).lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def lerp_hex(color_a, color_b, t):
    """رنگ میانی بین دو رنگ؛ `t` بین ۰ (رنگ اول) و ۱ (رنگ دوم)."""
    t = 0.0 if t < 0 else (1.0 if t > 1 else float(t))
    a, b = _hex_to_rgb(color_a), _hex_to_rgb(color_b)
    return _rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def gradient_colors(color_a, color_b, steps):
    """فهرست رنگ‌های یک گرادیان با تعداد مشخص؛ دو سرِ آن دقیقاً همان رنگ‌هاست."""
    if steps < 1:
        raise ValueError("تعداد گام‌های گرادیان باید حداقل ۱ باشد")
    if steps == 1:
        return [normalize_hex(color_a)]
    return [lerp_hex(color_a, color_b, i / (steps - 1)) for i in range(steps)]


def paint_gradient(canvas, width, height, color_a, color_b, steps=None):
    """گرادیان افقی روی یک Canvas می‌کشد (نوار نئونی سربرگ).

    چرا Canvas؟ تنها راه گرادیان در Tk همین است. عمداً نوار باریک (۴px) است تا
    رسم سبک بماند و پنجره کند نشود. اگر بومِ واقعی در دسترس نباشد (تست‌ها با
    Tk جعلی)، بی‌صدا کاری نمی‌کند.
    """
    if width <= 0 or height <= 0:
        return []
    steps = steps or max(2, min(120, int(width)))
    colors = gradient_colors(color_a, color_b, steps)
    try:
        canvas.delete("gradient")
        ids = []
        for index, color in enumerate(colors):
            x0 = width * index / steps
            x1 = width * (index + 1) / steps + 1     # +۱ برای نبود شکاف بین قطعه‌ها
            ids.append(canvas.create_rectangle(
                x0, 0, x1, height, fill=color, outline=color, tags="gradient"))
        return ids
    except Exception:       # Tk جعلی/بوم بسته — ظاهر نباید برنامه را بشکند
        return []


def neon_strip(parent, palette=None, height=4, initial_width=1200):
    """نوار گرادیانی نئونی زیر سربرگ — امضای ظاهری ICT Analyzer.

    همهٔ پنجره‌ها (اصلی، ورود، کاربران) این نوار را از همین تابع می‌گیرند تا
    کد تکرار نشود (قانون ۴). با تغییر عرض پنجره دوباره کشیده می‌شود.

    `import tkinter` عمداً داخل تابع است تا `theme.py` بدون tkinter هم import شود
    (تست‌های منطقی روی لینوکس).
    """
    import tkinter as tk
    p = palette or current()
    strip = tk.Canvas(parent, height=height, bg=p["ACCENT"], bd=0, highlightthickness=0)
    strip.pack(fill="x")
    strip.bind("<Configure>", lambda event: paint_gradient(
        strip, event.width, height, p["ACCENT"], p["ACCENT_DEEP"]))
    paint_gradient(strip, initial_width, height, p["ACCENT"], p["ACCENT_DEEP"])
    return strip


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
    """ترکیب پایهٔ خنثی + لهجه ← دیکشنری کامل رنگ‌های تم.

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
    """نام تم ذخیره‌شده را برمی‌گرداند (فایل نبود/خراب ← پیش‌فرض)."""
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
    # جهت راست‌به‌چپ:
    # نکتهٔ مهم Tk: tk.Text گزینهٔ «justify» ندارد (فقط tk.Entry دارد). راست‌چینی
    # متن داخل Text فقط با «tag» ممکن است — تابع rtl_text همین کار را می‌کند.
    root.option_add("*Text*wrap", "word")
    root.option_add("*Entry*justify", "right")
    darken_window_frame(root)


_WIN_ICON_REFS = []


def set_app_user_model_id(app_id="ICT.Printer.App"):
    """جداسازی پنجره از آیکون پیش‌فرض python.exe در نوار وظیفهٔ ویندوز."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id))
        return True
    except Exception:
        logger.debug("SetCurrentProcessExplicitAppUserModelID failed", exc_info=True)
        return False


def apply_app_icon(window):
    """آیکون برنامه را روی پنجره می‌گذارد (۱.۴۸.۰) — بهترین تلاش، هیچ‌وقت استثنا.

    همان `Assets/ICTPrinter.ico` که exe با آن ساخته می‌شود؛ در لینوکس/محیط تست
    (بدون .ico یا بدون پشتیبانی Tk) بی‌صدا رد می‌شود تا برنامه بالا بیاید.
    """
    try:
        import config
        path = getattr(config, "ICON_PATH", "")
        if not (path and os.path.isfile(path)):
            return ""
        applied = False
        try:
            window.iconbitmap(default=path)
            applied = True
        except Exception:
            logger.debug("iconbitmap(default=...) failed", exc_info=True)
        try:
            window.iconbitmap(path)
            applied = True
        except TypeError:
            pass
        except Exception:
            logger.debug("iconbitmap(path) failed", exc_info=True)

        if hasattr(window, "iconphoto"):
            try:
                import tkinter as tk
                assets_dir = os.path.dirname(path)
                photos = []
                for name in ("icon-256.png", "icon-64.png", "icon-32.png"):
                    png_path = os.path.join(assets_dir, name)
                    if os.path.isfile(png_path):
                        photos.append(tk.PhotoImage(master=window, file=png_path))
                if photos:
                    window.iconphoto(True, *photos)
                    window._app_icon_photos = photos
                    applied = True
            except Exception:
                logger.debug("iconphoto fallback failed", exc_info=True)

        if sys.platform == "win32" and hasattr(window, "winfo_id"):
            try:
                import ctypes
                from ctypes import wintypes
                window.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.GetSystemMetrics.argtypes = [ctypes.c_int]
                user32.GetSystemMetrics.restype = ctypes.c_int
                user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
                user32.LoadImageW.restype = wintypes.HANDLE
                user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                                wintypes.WPARAM, wintypes.LPARAM]
                user32.SendMessageW.restype = wintypes.LPARAM
                h_small = user32.LoadImageW(None, path, 1,
                                            user32.GetSystemMetrics(49) or 16,
                                            user32.GetSystemMetrics(50) or 16, 0x0010)
                h_big = user32.LoadImageW(None, path, 1,
                                          user32.GetSystemMetrics(11) or 32,
                                          user32.GetSystemMetrics(12) or 32, 0x0010)
                if h_small:
                    user32.SendMessageW(hwnd, 0x0080, 0, h_small)
                    _WIN_ICON_REFS.append(h_small)
                    applied = True
                if h_big:
                    user32.SendMessageW(hwnd, 0x0080, 1, h_big)
                    _WIN_ICON_REFS.append(h_big)
                    applied = True
            except Exception:
                logger.debug("Win32 WM_SETICON on Tk window failed", exc_info=True)
        return path if applied else ""
    except Exception:
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
    return ""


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
        logger.debug("exception swallowed (A14)", exc_info=True)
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
    style.configure("TButton", font=font, padding=7, background=p["BUTTON"],
                    foreground=p["TEXT"], bordercolor=p["BORDER"], relief="flat")
    style.map("TButton",
              background=[("pressed", p["BUTTON_HOVER"]), ("active", p["BUTTON_HOVER"])],
              foreground=[("disabled", p["MUTED"])])
    style.configure("TCombobox", padding=6, fieldbackground=p["FIELD"],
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
                    padding=(18, 9), font=("Vazirmatn", 9, "bold"),
                    bordercolor=p["BORDER"], lightcolor=p["CARD"], darkcolor=p["CARD"])
    style.map("TNotebook.Tab",
              background=[("selected", p["CARD"]), ("active", p["BUTTON"])],
              foreground=[("selected", p["ACCENT"]), ("active", p["TEXT"])])
    # ردیف‌های بلندتر (۳۰px) و سرستونِ پرتر — خوانایی جدول مثل جدول‌های مدرن
    style.configure("Treeview", rowheight=30, font=font, background=p["CARD"],
                    fieldbackground=p["CARD"], foreground=p["TEXT"],
                    bordercolor=p["BORDER"], lightcolor=p["CARD"], darkcolor=p["CARD"])
    style.map("Treeview", background=[("selected", p["ACCENT_DEEP"])],
              foreground=[("selected", WHITE)])
    style.configure("Treeview.Heading", font=("Vazirmatn", 9, "bold"),
                    background=p["SURFACE"], foreground=p["TEXT"],
                    relief="flat", bordercolor=p["BORDER"], padding=(10, 6))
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


# تنظیمات ظاهری فیلدهای متنی (tk.Entry / tk.Text) — منبع واحد (قانون ۴).
# چرا لازم است؟ ویجت‌های tk به‌طور پیش‌فرض حاشیهٔ فرورفته و کادر سفیدِ ویندوز دارند و
# رنگ متن/مکان‌نما/انتخاب را از تم نمی‌گیرند؛ نتیجه: تکه‌های سفید و متن محو.
# این تابع همان چند آرگومان را یک‌جا برمی‌گرداند تا در همهٔ پنجره‌ها یکسان باشد.
# نکته: فقط آرگومان‌هایی را برمی‌گرداند که هیچ‌کدام از ویجت‌ها به‌صورت صریح نمی‌فرستند
# (bg/fg/مکان‌نما/حاشیه) تا خطای «multiple values for keyword argument» رخ ندهد.
FIELD_WIDGET_KEYS = frozenset({
    "bg", "fg", "insertbackground", "selectbackground", "selectforeground",
    "relief", "bd", "highlightthickness", "highlightbackground", "highlightcolor",
})


def restyle_widget_tree(widget, palette=None):
    """رنگ‌های یک پنجره و همهٔ فرزندانش را با پالت تازه عوض می‌کند (تم آنی).

    چرا لازم است؟ صاحب پروژه دید «تم‌ها روی برنامه اعمال نمی‌شوند» — چون کد قبلی
    فقط نام تم را ذخیره می‌کرد و می‌گفت «برنامه را ببندید و باز کنید». حالا همان
    لحظه اعمال می‌شود.

    نگاشت نقش‌ها بر اساس پس‌زمینهٔ فعلی ویجت انجام می‌شود (قبل ← بعد): هر ویجتی که
    رنگش با یک نقش قبلی برابر بود، رنگ نقش جدید را می‌گیرد. ویجت‌هایی که رنگ
    سفارشی دارند (مثل صفحهٔ سفید پیش‌نمایش) دست‌نخورده می‌مانند.
    """
    old = WATCHED_PALETTE.get("palette")
    new = palette or current()
    if not old or old is new:
        return 0
    # نگاشت نقش‌های پایه
    role_map = {}
    for role in ("BG", "SURFACE", "CARD", "FIELD", "BUTTON", "BUTTON_HOVER",
                 "BORDER", "SEPARATOR", "TEXT", "MUTED", "ACCENT", "ACCENT_DEEP",
                 "BANNER", "BANNER_SUB", "BANNER_BTN", "BANNER_BTN_HOVER",
                 "BANNER_BTN_FG", "DANGER_BTN", "STATUS_BAR", "CANVAS", "ERROR", "OK",
                 "WARN", "SAVE_BTN", "ON_ACCENT", "BANNER_INK", "TITLE_BAND"):
        if role in old and role in new:
            role_map[normalize_hex(old[role])] = new[role]
    if not role_map:
        return 0

    changed = 0
    stack = [widget]
    while stack:
        current_widget = stack.pop()
        for option in ("background", "foreground", "bg", "fg",
                       "activebackground", "activeforeground",
                       "highlightbackground", "highlightcolor",
                       "insertbackground", "selectbackground"):
            try:
                value = current_widget.cget(option)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                continue
            if not isinstance(value, str):
                continue
            try:
                key = normalize_hex(value)
            except ValueError:
                continue
            if key in role_map and role_map[key] != value:
                try:
                    current_widget.configure(**{option: role_map[key]})
                    changed += 1
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    pass
        try:
            stack.extend(current_widget.winfo_children())
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            continue
    return changed


WATCHED_PALETTE = {}


def entry_widget_kwargs(palette=None):
    """آرگومان‌های رنگ/حاشیهٔ فیلد متنی از پالت — برای استفاده با splat در ویجت.

    نمونه: `tk.Entry(..., **theme.entry_widget_kwargs(_P))`
    """
    p = palette or current()
    return {
        "bg": p["FIELD"],
        "fg": p["TEXT"],
        "insertbackground": p["TEXT"],
        "selectbackground": p["ACCENT_DEEP"],
        "selectforeground": WHITE,
        "relief": "flat",
        "bd": 0,
        "highlightthickness": 1,
        "highlightbackground": p["BORDER"],
        "highlightcolor": p["ACCENT"],
    }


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
