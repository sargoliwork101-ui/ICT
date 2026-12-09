# -------------------------------------------------------------------
# Project: ICT Printer
# Module: شناسهٔ ضدتکرار PASS — کاتالوگ بخش‌ها و تبدیل‌ها (منبع واحد)
# Version: 1.35.0
# -------------------------------------------------------------------
"""منبع واحد «بخش‌های شناسهٔ تکرار PASS» (از ۱.۳۳.۰ بخشی از تنظیمات هر کاربر).

تصمیم صاحب پروژه: این تیک‌ها **داخل پنجرهٔ کاربران و برای هر کاربر** تعیین می‌شوند
(نه در تنظیمات عمومی برنامه).

- شناسه = ترکیبِ مقدارِ بخش‌های تیک‌خورده با « | »؛ فیلد خالی نادیده گرفته می‌شود.
- **هیچ بخشی تیک نخورده = ضدتکرار خاموش** (هر PASS مثل FAIL هر بار چاپ می‌شود).
- ذخیره در ستون ``dedup_parts`` جدول ``users`` به‌صورت متن جداشده با کاما.
- مقدار ``NULL`` یعنی «هنوز تنظیم نشده» (کاربر قدیمی) → پیش‌فرضِ تاریخی
  ``serial,date,time`` استفاده می‌شود؛ رشتهٔ خالی یعنی «خاموش» و با NULL یکی نیست.

این فایل به tkinter/دیتابیس وابسته نیست (قانون ۴).
"""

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
