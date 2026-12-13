# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رندر متن‌های کاربر با متغیرهای مجاز ({serial}, {date}, {time}, …)
# Version: 1.48.0
# -------------------------------------------------------------------

import re

# متغیرهای مجاز — خارج از این‌ها دست نخورده باقی می‌مانند (بدون eval و بدون format خطرناک)
ALLOWED_VARIABLES = ("serial", "date", "time", "status", "filename", "id",
                     "user", "user-code", "username", "user_code", "barcode")

# ۱.۴۹.۰: توضیح فارسی هر متغیر برای نمایش در تولتیپ‌های برنامه و راهنما
VARIABLE_TOOLTIPS = {
    "serial": "شماره سریال برد از فایل گزارش",
    "barcode": "بارکد قطعه (همان سریال گزارش؛ قابل برش مثل {barcode,2,10})",
    "date": "تاریخ تست از گزارش (یا تاریخ شمسی در حالت تاریخ شمسی)",
    "time": "ساعت تست از گزارش",
    "status": "نتیجهٔ تست (PASS یا FAIL)",
    "filename": "نام فایل گزارش ICT",
    "id": "شناسهٔ یکتای گزارش (برای تشخیص تکرار)",
    "user": "نام کاربری اپراتور واردشده ({USER})",
    "user-code": "کد کاربر تعیین‌شده در صفحهٔ کاربران ({USER-CODE})",
    "username": "نام کاربری اپراتور (معادل {USER})",
    "user_code": "کد کاربر (معادل {USER-CODE})",
    "code": "کد نمونهٔ شاهد",
    "title": "عنوان نمونهٔ شاهد",
}

# ۱.۴۵.۰: «برش» اختیاری برای همهٔ متغیرهای مجاز — {barcode,2,10} یعنی از کاراکتر ۲
# تا ۱۰ (شمارش از ۱، دوسر بسته). ۱.۴۹.۰: پذیرش خط تیره برای {USER-CODE}.
_VAR_RE = re.compile(
    r"\{([A-Za-z_][A-Za-z0-9_-]*)"
    r"(?:\s*,\s*(?:(short|compact)|([0-9۰-۹٠-٩]*)\s*(?:,\s*([0-9۰-۹٠-٩]*)\s*)?))?\}",
    re.IGNORECASE)


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_slice(text):
    """«۲،۱۰» → (2, 10)؛ خالی = None؛ ارقام فارسی پذیرفته می‌شود؛ نامعتبر = ValueError."""
    raw = str(text if text is not None else "").strip().translate(_DIGITS)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"«{text}» عدد معتبری برای برش نیست")


def slice_value(value, start=None, end=None):
    """برش کاراکتری با شمارش از ۱ و دوسر بسته: (۲،۱۰) = کاراکترهای ۲..۱۰.

    هر کدام None باشد یعنی «از ابتدا» / «تا آخر». خارج از طول متن، به طول متن
    بریده می‌شود (هیچ خطایی نمی‌دهد — لیبل نباید به‌خاطر یک عدد خالی بماند).
    """
    text = "" if value is None else str(value)
    if start is None and end is None:
        return text
    first = 1 if start is None else int(start)
    last = len(text) if end is None else int(end)
    if first < 1:
        first = 1
    if last > len(text):
        last = len(text)
    if last < first or first > len(text):
        return ""
    return text[first - 1:last]



_DATE_PARTS_RE = re.compile(r"^([0-9۰-۹٠-٩]{2,4})([/.-])([0-9۰-۹٠-٩]{2})\2([0-9۰-۹٠-٩]{2,4})$")
_TIME_RE = re.compile(r"^([0-9۰-۹٠-٩]{2}:[0-9۰-۹٠-٩]{2})(?::[0-9۰-۹٠-٩]{2})?$")


def format_datetime_value(key, option, value):
    """گزینهٔ اختیاری را فقط روی قالب شناخته‌شده و بدون تغییر تقویم اعمال می‌کند."""
    raw = "" if value is None else str(value)
    if key == "date":
        match = _DATE_PARTS_RE.fullmatch(raw)
        if not match:
            return raw
        first, sep, middle, last = match.groups()
        if len(first) not in (2, 4) or len(last) not in (2, 4) or (len(first) == 4 and len(last) == 4):
            return raw
        if option == "compact":
            return first + middle + last
        if option == "short":
            return sep.join((first[-2:] if len(first) == 4 else first, middle,
                             last[-2:] if len(last) == 4 else last))
    if key == "time" and option == "short":
        match = _TIME_RE.fullmatch(raw)
        return match.group(1) if match else raw
    return raw


def known_variables():
    return list(ALLOWED_VARIABLES)


def render_template(template, context, variables=None):
    """جایگزینی {variable} های مجاز با مقادیر context؛ بقیهٔ کروشه‌ها دست‌نخورده می‌مانند.

    ``variables``: متغیرهای اضافیِ یک متن خاص (مثل `{code}`/`{title}` در برگهٔ
    «نمونه شاهد»). پیش‌فرض `None` = فقط `ALLOWED_VARIABLES` — رفتار قبلی عوض نمی‌شود.

    به بزرگ/کوچک‌نویسی حساس نیست: {id} = {ID} = {Id}.
    — id:        شناسهٔ یکتای گزارش (همان چیزی که ضدچاپ تکراری استفاده می‌کند)
    — user:      کدِ کاربری که وارد برنامه شده است (اگر کد نداشته باشد، نام کاربری)
    — username:  نام کاربریِ وارد‌شده
    — user_code: کدِ کاربر (مستقل از fallback؛ اگر کد نداشته باشد خالی)
    """
    if not template:
        return ""
    ctx = {}
    for key, value in (context or {}).items():
        if isinstance(key, str):
            ctx[key.lower()] = value

    allowed = set(ALLOWED_VARIABLES)
    if variables:
        allowed |= {str(name).strip().lower() for name in variables}

    def _sub(match):
        key = match.group(1).lower()
        option, raw_start, raw_end = match.group(2), match.group(3), match.group(4)
        if key not in allowed or key not in ctx:
            return match.group(0)
        value = ctx[key]
        if option:
            option = option.lower()
            if (key, option) not in (("date", "short"), ("date", "compact"), ("time", "short")):
                return match.group(0)
            return format_datetime_value(key, option, value)
        if raw_start is None:
            return "" if value is None else str(value)
        try:
            first = parse_slice(raw_start)
            last = parse_slice(raw_end)
        except ValueError:
            return match.group(0)          # عدد نامعتبر ← متن دست‌نخورده می‌ماند
        return slice_value(value, first, last)

    return _VAR_RE.sub(_sub, str(template))
