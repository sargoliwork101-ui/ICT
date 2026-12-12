# -------------------------------------------------------------------
# Project: ICT Printer
# Module: حالت تاریخ و ساعت روی لیبل — «مثل حالا (میلادی)» یا «شمسی و فارسی»
# Version: 1.48.0
# -------------------------------------------------------------------
"""دو حالتی که صاحب پروژه برای تاریخ و ساعت داخل کادرها خواسته (۱.۴۸.۰):

«تاریخ و ساعت داخل کادرها باید دو حالت داشته باشد: فونت وزیرمتن + تاریخ شمسی،
یا مثل الان.»

- ``as_is`` (پیش‌فرض، «مثل حالا»): هر چه در سربرگ گزارش هست، بدون تغییر چاپ
  می‌شود — ``01/05/26`` و ``07:28:43``. این رفتار تا ۱.۴۷.۰ بود و دست نمی‌خورد.
- ``jalali`` («شمسی و فارسی»): همان تاریخ با تقویم شمسی و ارقام فارسی نوشته
  می‌شود (``۱۴۰۴/۱۰/۱۵`` و ``۰۷:۲۸:۴۳``). چاپ برنامه از پیش با فونت Vazirmatn
  است (`printing.PRINT_FONT`)، پس همین حالت یعنی «وزیرمتن + شمسی» بدون هیچ
  فونت تازه‌ای.

چرا ماژول جدا؟ این تبدیل باید **فقط یک‌جا** انجام شود: پایش خودکار، چاپ تست
Tk، پیش‌نمایش و برگهٔ شاهد همه از همین یک قاعده رد می‌شوند؛ اگر هر جا خودش
تبدیل کند، دیر یا زود یکی میلادی می‌ماند.

قاعدهٔ ایمنی: اگر تاریخ سربرگ خوانا نبود (مثلاً خالی یا قالب ناشناس)، متن اصلی
**دست‌نخورده** می‌ماند — لیبل به‌خاطر یک تاریخِ بد خالی نمی‌شود.
"""

from datetime import datetime

import jalali

MODE_AS_IS = "as_is"
MODE_JALALI = "jalali"
MODES = (MODE_AS_IS, MODE_JALALI)
DEFAULT = MODE_AS_IS

# نام فارسی هر حالت (دکمه‌ها/برچسب‌های رابط)
LABELS = {
    MODE_AS_IS: "مثل حالا (میلادی)",
    MODE_JALALI: "شمسی و فارسی (Vazirmatn)",
}

# توضیح یک‌خطی زیر انتخاب حالت
HINTS = {
    MODE_AS_IS: "تاریخ و ساعت همان‌طور که در گزارش است چاپ می‌شود: 01/05/26 · 07:28:43",
    MODE_JALALI: "تاریخ شمسی با ارقام فارسی و فونت Vazirmatn: ۱۴۰۴/۱۰/۱۵ · ۰۷:۲۸:۴۳",
}

# نام مستعارهایی که ممکن است از kv قدیمی یا رابط بیایند
_ALIASES = {
    "": MODE_AS_IS, "as_is": MODE_AS_IS, "asis": MODE_AS_IS, "same": MODE_AS_IS,
    "gregorian": MODE_AS_IS, "miladi": MODE_AS_IS, "milady": MODE_AS_IS,
    "off": MODE_AS_IS, "0": MODE_AS_IS, "false": MODE_AS_IS,
    "jalali": MODE_JALALI, "jalaly": MODE_JALALI, "shamsi": MODE_JALALI,
    "persian": MODE_JALALI, "fa": MODE_JALALI, "on": MODE_JALALI, "1": MODE_JALALI,
    "true": MODE_JALALI,
}


def normalize(mode):
    """هر ورودی (None/رشته/بولین) → یکی از `MODES`؛ ناشناخته = پیش‌فرض."""
    if isinstance(mode, bool):
        return MODE_JALALI if mode else MODE_AS_IS
    if mode is None:
        return DEFAULT
    key = str(mode).strip().lower().replace("-", "_").replace(" ", "_")
    return _ALIASES.get(key, DEFAULT)


def label(mode):
    """نام فارسی حالت (برای دکمه/برچسب)."""
    return LABELS[normalize(mode)]


def hint(mode):
    """توضیح یک‌خطی همان حالت."""
    return HINTS[normalize(mode)]


def uses_jalali(mode):
    """این حالت تاریخ شمسی می‌خواهد؟"""
    return normalize(mode) == MODE_JALALI


def parse_report_date(text):
    """تاریخ سربرگ گزارش → ``datetime``؛ ناشناخته → None.

    قالب گزارش ICT ``MM/DD/YY`` است (مثل ``01/05/26`` = ۵ ژانویهٔ ۲۰۲۶).
    قالب‌های دیگر هم که در فایل‌های مشتری دیده شده پذیرفته می‌شوند:
    ``MM/DD/YYYY``، ``YYYY/MM/DD`` و ``YYYY-MM-DD`` (با یا بدون ساعت).
    """
    raw = str(text if text is not None else "").strip()
    if not raw:
        return None
    # ارقام فارسی/عربی → لاتین (اگر کاربر یا گزارش فارسی نوشته باشد)
    raw = raw.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    moment = jalali.parse(raw)          # 2026-01-05 / 2026/01/05 (با یا بدون ساعت)
    if moment is not None:
        return moment
    head = raw.split()[0] if raw.split() else raw
    for pattern in ("%m/%d/%y", "%m/%d/%Y", "%y/%m/%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(head, pattern)
        except ValueError:
            continue
    return None


def jalali_date(text):
    """تاریخ سربرگ با تقویم شمسی و ارقام فارسی؛ ناشناخته → همان متن اصلی."""
    moment = parse_report_date(text)
    if moment is None:
        return str(text or "")
    return jalali.format_date(moment)


def persian_digits(text):
    """هر عدد لاتین را فارسی می‌کند (فقط ارقام؛ بقیهٔ کاراکترها دست‌نخورده)."""
    return jalali.fa_digits(text)


def jalali_time(text):
    """ساعت سربرگ با ارقام فارسی و همان ترتیب (``07:28:43`` ← ``۰۷:۲۸:۴۳``)."""
    raw = str(text if text is not None else "").strip()
    return persian_digits(raw) if raw else raw


def convert(parsed, mode):
    """نسخهٔ تازه‌ای از ``parsed`` با تاریخ/ساعتِ حالتِ انتخاب‌شده.

    - حالت «مثل حالا» → همان دیکشنری، بدون هیچ تغییری (رفتار قبلی).
    - حالت «شمسی» → فقط دو کلید ``date`` و ``time`` عوض می‌شوند؛ بقیه
      (سریال، وضعیت، شناسهٔ ضدتکرار) دست‌نخورده‌اند تا قاعدهٔ تکرار خراب نشود.
    """
    data = dict(parsed or {})
    if not uses_jalali(mode):
        return data
    data["date"] = jalali_date(data.get("date", ""))
    data["time"] = jalali_time(data.get("time", ""))
    return data


def sample_text(mode):
    """نمونهٔ کوچک برای پیش‌نمایش در رابط (بدون نیاز به گزارش)."""
    if uses_jalali(mode):
        return "۱۴۰۴/۱۰/۱۵ · ۰۷:۲۸:۴۳"
    return "01/05/26 · 07:28:43"
