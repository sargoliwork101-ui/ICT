# -------------------------------------------------------------------
# Project: ICT Printer
# Module: سبک متن (ضخیم/مورب/زیرخط/خط‌خورده) — خالص و بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""سبک متن هر کادر/کد شاهد در یک‌جا — خواستهٔ صاحب پروژه (۱.۴۵.۰):

«کنار اندازهٔ فونت، بولد، ایتالیک، زیرخط و خط‌روی متن را با آیکون اضافه کن.»

چرا ماژول جدا؟ همان مقدار در سه جا لازم است و نباید سه‌بار تفسیر شود:
  ۱) چاپ واقعی (GDI ویندوز) ← `font_flags()` با کلیدهای وزن/مورب/زیرخط/خط‌خورده
  ۲) پیش‌نمایش وب/WebView2 ← `to_css()`
  ۳) پیش‌نمایش Tk ← `tk_options()`

قالب ذخیره‌سازی هم یک رشتهٔ کوتاه است تا هم در kv (SQLite) جا شود و هم در ستون
`style` جدول `witness_samples`: `"bold,italic"` — ترتیب ثابت `KEYS`، حروف کوچک،
بدون فاصله. رشتهٔ ناشناخته بی‌صدا نادیده گرفته می‌شود (لیبل نباید خراب شود).
"""

# ترتیب ثابت — همان ترتیب دکمه‌های رابط: ضخیم، مورب، زیرخط، خط‌خورده
KEYS = ("bold", "italic", "underline", "strike")

# نام فارسی هر سبک (برای پیام‌ها و خط خلاصه)
LABELS = {
    "bold": "ضخیم",
    "italic": "مورب",
    "underline": "زیرخط",
    "strike": "خط‌خورده",
}

# نام‌هایی که ممکن است از سمت رابط/دیتابیس قدیمی بیایند
ALIASES = {
    "b": "bold", "bold": "bold", "bolded": "bold", "weight": "bold",
    "i": "italic", "italic": "italic", "italics": "italic",
    "u": "underline", "under": "underline", "underline": "underline",
    "s": "strike", "strike": "strike", "strikethrough": "strike",
    "strikeout": "strike", "line-through": "strike", "linethrough": "strike",
}

# مقادیری که یعنی «روشن» — هر چیز دیگری یعنی خاموش
_TRUTHY = {"1", "true", "yes", "on", "bold", "italic", "underline", "strike"}


def empty():
    """سبکِ خالی (همه خاموش) — یک نمونهٔ تازه در هر فراخوانی."""
    return {key: False for key in KEYS}


def _is_on(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if value is None:
        return False
    return str(value).strip().lower() in _TRUTHY


def normalize(style=None):
    """هر ورودی (None/دیکشنری/رشته/بولین‌های جدا) → دیکشنری بولیِ کامل.

    - ``None`` یا رشتهٔ خالی ← همه خاموش
    - ``"bold,italic"`` / ``"bold italic"`` / ``"bold+italic"`` ← همان دو
    - دیکشنری با کلیدهای ``KEYS`` (یا نام مستعار مثل ``strikeout``) ← همان
    - مقدار ``"0"``/``"false"`` برای هر کلید یعنی خاموش (فرم‌های وب این‌طور می‌فرستند)
    """
    out = empty()
    if style is None:
        return out
    if isinstance(style, dict):
        for raw_key, value in style.items():
            key = ALIASES.get(str(raw_key).strip().lower())
            if key is None:
                continue
            out[key] = _is_on(value)
        return out
    if isinstance(style, (list, tuple, set)):
        for item in style:
            key = ALIASES.get(str(item).strip().lower())
            if key is not None:
                out[key] = True
        return out
    if isinstance(style, bool):
        out["bold"] = style
        return out
    text = str(style).strip().lower()
    if not text or text in ("0", "none", "plain", "off"):
        return out
    for chunk in text.replace("+", ",").replace(";", ",").replace(" ", ",").split(","):
        key = ALIASES.get(chunk.strip())
        if key is not None:
            out[key] = True
    return out


def to_string(style=None):
    """سبک → رشتهٔ ذخیره‌سازیِ کوتاه (همیشه با ترتیب ثابت `KEYS`)."""
    flags = normalize(style)
    return ",".join(key for key in KEYS if flags.get(key))


def is_plain(style=None):
    """هیچ سبکی روشن نیست؟ (برای پیام‌های کوتاه‌تر)"""
    return not any(normalize(style).values())


def label(style=None):
    """«ضخیم، مورب» یا «ساده» — برای نوار وضعیت و خط خلاصه."""
    flags = normalize(style)
    on = [LABELS[key] for key in KEYS if flags[key]]
    return "، ".join(on) if on else "ساده"


def font_flags(style=None):
    """کلیدهای CREATE_FONT ویندوز/`win32ui.CreateFont` برای سبکِ داده‌شده.

    ویندوز «ضخیم» را با وزن ۷۰۰ (FW_BOLD) می‌فهمد، نه با یک بولین؛ بقیه بولین‌اند.
    """
    flags = normalize(style)
    return {
        "weight": 700 if flags["bold"] else 400,
        "italic": bool(flags["italic"]),
        "underline": bool(flags["underline"]),
        "strikeout": bool(flags["strike"]),
    }


def font_specs(name, height_px, style=None, quality=1):
    """فهرستِ تلاش‌های ساختِ فونت GDI (از کامل‌ترین به ساده‌ترین) — ۱.۴۸.۰.

    **باگ واقعی (گزارش صاحب پروژه: «اندازهٔ فونت دیگر کار نمی‌کند»):** از ۱.۴۵.۰
    کلیدِ «خط‌خورده» با نامِ ``strikeout`` به `win32ui.CreateFont` داده می‌شد، ولی
    pywin32 همان فیلدِ LOGFONT را با نامِ ``strikeOut`` می‌شناسد. نتیجه: استثنا →
    `font = None` → ویندوز با فونتِ پیش‌فرضِ DC چاپ می‌کرد و **اندازهٔ فونتِ کاربر
    بی‌اثر می‌شد** (چیدمان با اندازهٔ درست، ولی حروف کوچک/بزرگ نمی‌شدند).

    این تابع چند نسخهٔ سازگار می‌سازد تا هر نسخهٔ pywin32 یکی را بپذیرد:
      ۱) کامل با ``strikeOut`` (نامِ رسمی LOGFONT)
      ۲) کامل با ``strikeout`` (اگر کسی این را قبول کند)
      ۳) بدون کلیدِ خط‌خورده (وزن/مورب/زیرخط سالم می‌مانند)
      ۴) حداقلی (فقط نام/اندازه/کیفیت) — اندازهٔ فونت هرگز از دست نمی‌رود
    """
    flags = font_flags(style)
    base = {"name": str(name or ""), "height": -int(height_px), "quality": int(quality)}
    decorated = {
        "weight": flags["weight"],
        "italic": flags["italic"],
        "underline": flags["underline"],
    }
    specs = []
    for key in ("strikeOut", "strikeout"):
        spec = dict(base)
        spec.update(decorated)
        spec[key] = bool(flags["strikeout"])
        specs.append(spec)
    plain = dict(base)
    plain.update(decorated)
    specs.append(plain)
    specs.append(dict(base))
    return specs


def to_css(style=None):
    """رشتهٔ CSS برای پیش‌نمایش وب — ترتیب: وزن، سبک، خط‌ها."""
    flags = normalize(style)
    parts = [
        "font-weight:700" if flags["bold"] else "font-weight:400",
        "font-style:italic" if flags["italic"] else "font-style:normal",
    ]
    decoration = []
    if flags["underline"]:
        decoration.append("underline")
    if flags["strike"]:
        decoration.append("line-through")
    parts.append("text-decoration:" + (" ".join(decoration) if decoration else "none"))
    return ";".join(parts)


def tk_options(style=None):
    """گزینه‌های سبکِ فونت Tk: «bold italic underline overstrike».

    Tk برای خط‌خورده نام ``overstrike`` دارد (نه strikeout) — همین‌جا ترجمه می‌شود
    تا هر جای دیگری مجبور نباشد این جزئیات را بداند.
    """
    flags = normalize(style)
    opts = []
    if flags["bold"]:
        opts.append("bold")
    if flags["italic"]:
        opts.append("italic")
    if flags["underline"]:
        opts.append("underline")
    if flags["strike"]:
        opts.append("overstrike")
    return " ".join(opts)


def tk_font_tuple(family, size, style=None):
    """(خانواده، اندازه، «bold italic …») — آمادهٔ پاس دادن به Tk."""
    opts = tk_options(style)
    return (family, size, opts) if opts else (family, size)


def from_form(payload):
    """سبک از یک payload وب: ``{"bold": True, "italic": "on", …}`` → رشته."""
    return to_string(payload)
