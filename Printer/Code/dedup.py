# -------------------------------------------------------------------
# Project: ICT Printer
# Module: شناسهٔ ضدتکرار PASS — کاتالوگ بخش‌ها و تبدیل‌ها (منبع واحد)
# Version: 1.48.0
# -------------------------------------------------------------------
"""منبع واحد «بخش‌های شناسهٔ تکرار PASS» (از ۱.۳۳.۰ بخشی از تنظیمات هر کاربر).

این تیک‌ها **داخل پنجرهٔ کاربران و برای هر کاربر** تعیین می‌شوند
(نه در تنظیمات عمومی برنامه). هنگام پردازش گزارش، فقط تیک‌های کاربری که گزارش
را پردازش می‌کند اعمال می‌شوند؛ حسابی که هیچ گزینه‌ای را انتخاب نکرده، ضدتکرار
برای آن حساب خاموش است.

- شناسه = ترکیبِ مقدارِ بخش‌های تیک‌خورده با « | »؛ فیلد خالی نادیده گرفته می‌شود.
- **هیچ بخشی در هیچ حسابی تیک نخورده = ضدتکرار خاموش** (لیبل هر بار چاپ می‌شود؛
  خواستهٔ صاحب پروژه در ۱.۶۶.۸۰).
- **وقتی تیک‌ها خورده‌اند**، کنار شرط‌های بالا یک شرط همیشه هست: «یک‌بار چاپ برچسب»
  — با هر چاپ موفق «کد» برگه ثبت می‌شود و دیگر برای همان کد برچسبی چاپ نمی‌شود.
- FAIL تکرار برایش مهم نیست: هر بار چاپ می‌شود.
- ذخیره در ستون ``dedup_parts`` جدول ``users`` به‌صورت متن جداشده با کاما.
- مقدار ``NULL`` یعنی «هنوز تنظیم نشده» (کاربر قدیمی) → پیش‌فرضِ تاریخی
  ``serial,date,time`` استفاده می‌شود؛ رشتهٔ خالی یعنی «خاموش» و با NULL یکی نیست.

**شرط‌های مستقل (درخواست صاحب پروژه، ۱.۶۶.۳۹):** «این‌ها باید توی دیتابیس
بمونه و هیچوقت چاپ نشه اگر این شرط‌ها تکرار شد» + «اگر یکیشون هم تکراری بود
پرینت نده». پس هر بخشِ تیک‌خورده یک **شرطِ مستقل** است: مقدارش بعد از هر چاپ
در دیتابیس ثبت می‌شود و گزارشِ تازه‌ای که **یکی از همین مقادیر** را داشته باشد
تکراری است — حتی اگر بقیهٔ بخش‌ها فرق کنند (مثلاً کپی با نامِ جدید ولی سریالِ
تکراری). تاریخ و ساعت وقتی هر دو تیک‌خورده‌اند **با هم یک شرط‌اند** («تاریخ
ساعت») تا بردِ جدیدِ همان روز که ساعتش فرق دارد چاپ شود.

این فایل به tkinter/دیتابیس وابسته نیست (قانون ۴).
"""

import re

# پیشوندِ کلیدهای شرط در جدول ``printed_ids`` (شناسه‌های قدیمی بدون این پیشوندند)
KEY_PREFIX = "g:"
_DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}$")
_DT_RE = re.compile(r"^\d{2}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$")

# (کلید، برچسب فارسی) — ترتیب = ترتیب نمایش تیک‌ها
CATALOG = (
    ("serial", "سریال (Serial Number)"),
    ("date", "تاریخ (Date)"),
    ("time", "ساعت (Time)"),
    ("filename", "نام فایل"),
)

KEYS = tuple(key for key, _label in CATALOG)
LABELS = dict(CATALOG)
ALL = frozenset(KEYS)

# پیش‌فرض تاریخی برنامه (همان رفتار نسخه‌های قبل از ۱.۳۳.۰)
DEFAULT = ("serial", "date", "time")

# جدول مهاجرت از کلید قدیمی «dedup_mode» (نسخه‌های خیلی قدیمی)
_LEGACY_MODES = {
    "datetime": ("date", "time"),
    "filename": ("filename",),
    "serial_datetime": ("serial", "date", "time"),
    "auto": ("serial", "date", "time"),
    "none": (),
}


def label(key):
    return LABELS.get(key, key)


def normalize(values):
    """بخش‌ها را به ترتیب استاندارد و بدون تکرار برمی‌گرداند (ناشناخته حذف)."""
    chosen = {str(v or "").strip() for v in (values or ())}
    return tuple(key for key in KEYS if key in chosen)


def unknown(values):
    """کلیدهای ناشناخته (برای پیام خطا)."""
    return [str(v).strip() for v in (values or ()) if str(v).strip() not in ALL]


def parse(text):
    """متن ذخیره‌شده در دیتابیس → تاپل بخش‌ها.

    ``None`` (یا مقدارِ تنظیم‌نشده) → پیش‌فرض تاریخی؛ رشتهٔ خالی → ``()`` (خاموش).
    """
    if text is None:
        return tuple(DEFAULT)
    return normalize(str(text).replace(";", ",").split(","))


def serialize(values):
    """تاپل بخش‌ها → متن ذخیره‌شدنی. ``()`` → رشتهٔ خالی (خاموش، نه NULL)."""
    return ",".join(normalize(values))


def is_off(values):
    return not normalize(values)


def summary(values, off_text="خاموش", dash="—"):
    """«سریال + تاریخ + ساعت» یا «خاموش» (برای ستون جدول/پیام)."""
    parts = normalize(DEFAULT if values is None else values)
    if not parts:
        return off_text
    if len(parts) == len(KEYS):
        return "همهٔ بخش‌ها"
    return " + ".join(LABELS[key].split(" (")[0] for key in parts)


def from_legacy_mode(mode):
    """کلید قدیمی ``dedup_mode`` → بخش‌ها (برای مهاجرت دیتابیس‌های قدیمی)."""
    return _LEGACY_MODES.get(str(mode or "").strip(), tuple(DEFAULT))


def to_text_csv(values):
    """همان ``serialize`` با نام گویاتر برای مستندسازی/تست."""
    return serialize(values)


# نام کوتاه فارسی برای پیام‌ها (۱.۶۶.۸۲)
SHORT = {"serial": "سریال/بارکد", "date": "تاریخ", "time": "ساعت", "filename": "نام فایل"}


def _values(parsed):
    """مقدارِ خام بخش‌های شرط، همان‌طور که در گزارش آمده (بدون فاصلهٔ اضافه)."""
    data = parsed or {}
    return {"serial": str(data.get("serial") or "").strip(),
            "date": str(data.get("date") or "").strip(),
            "time": str(data.get("time") or "").strip(),
            "filename": str(data.get("filename") or "").strip()}


def missing_parts(parsed, parts):
    """بخش‌های تیک‌خورده‌ای که **مقدارشان در گزارش خالی است** (به ترتیب کاتالوگ).

    ۱.۶۶.۸۲ (خواستهٔ صاحب پروژه): «اگر شرط روی هر چی باشه و خالی باشه نباید لیبل بده».
    خروجی خالی یعنی همهٔ شرط‌های تیک‌خورده مقدار دارند (یا هیچ تیکی نیست).
    """
    chosen = normalize(parts)
    if not chosen:
        return []
    values = _values(parsed)
    return [key for key, _label in CATALOG if key in chosen and not values.get(key)]


def condition_keys(parsed, parts):
    """کلیدهای «شرط‌های مستقل»ِ این گزارش برای ذخیره/بررسیِ ضدتکرار.

    هر بخشِ تیک‌خوردهِ دارایِ مقدار یک کلید می‌شود:
      * ``g:serial:<سریال>``
      * ``g:dt:<تاریخ> <ساعت>`` — تاریخ و ساعتِ تیک‌خورده با هم (هر دو تیک →
        «تاریخ ساعت» کامل؛ فقط یکی تیک → همان یکی)
      * ``g:name:<نام فایل>``
    خالی‌ها نادیده گرفته می‌شوند؛ بدون تیک → فهرست خالی (ضدتکرار خاموش).
    """
    parsed = parsed or {}
    chosen = normalize(parts)
    if not chosen:
        return []
    serial = str(parsed.get("serial") or "").strip()
    day = str(parsed.get("date") or "").strip()
    clock = str(parsed.get("time") or "").strip()
    name = str(parsed.get("filename") or "").strip()
    keys = []
    if "serial" in chosen and serial:
        keys.append(f"{KEY_PREFIX}serial:{serial}")
    dt = " ".join(value for key, value in (("date", day), ("time", clock))
                  if key in chosen and value)
    if dt:
        keys.append(f"{KEY_PREFIX}dt:{dt}")
    if "filename" in chosen and name:
        keys.append(f"{KEY_PREFIX}name:{name}")
    return keys


def keys_from_old_uid(uid):
    """کلیدهای شرط از شناسهٔ قدیمیِ ترکیبی — برای مهاجرتِ یک‌باره.

    شناسهٔ قدیمی «مقادیرِ با « | » به هم چسبیده» است؛ با ترتیب استاندارد
    (سریال ← تاریخ ← ساعت ← نام فایل) و تشخیصِ قالبِ تاریخ/ساعت تفکیک
    می‌شود. ناشناخته‌ها با احتیاط هم سریال هم نام حساب می‌شوند (پوششِ
    امن‌تر: تکراریِ اشتباه بهتر از چاپِ اشتباه است).
    """
    text = str(uid or "").strip()
    if not text or text.startswith(KEY_PREFIX):
        return []
    if _DT_RE.match(text):
        return [f"{KEY_PREFIX}dt:{text}"]
    pieces = [piece.strip() for piece in text.split(" | ") if piece.strip()]
    if not pieces:
        return []
    if len(pieces) == 1:
        single = pieces[0]
        if _DATE_RE.match(single) or _TIME_RE.match(single):
            return [f"{KEY_PREFIX}dt:{single}"]
        return [f"{KEY_PREFIX}serial:{single}", f"{KEY_PREFIX}name:{single}"]
    serial = day = clock = name = ""
    for index, piece in enumerate(pieces):
        if _DATE_RE.match(piece):
            day = piece
        elif _TIME_RE.match(piece):
            clock = piece
        elif index == 0:
            serial = piece
        else:
            name = f"{name} | {piece}" if name else piece
    keys = []
    if serial:
        keys.append(f"{KEY_PREFIX}serial:{serial}")
    dt = " ".join(value for value in (day, clock) if value)
    if dt:
        keys.append(f"{KEY_PREFIX}dt:{dt}")
    if name:
        keys.append(f"{KEY_PREFIX}name:{name}")
    return keys
