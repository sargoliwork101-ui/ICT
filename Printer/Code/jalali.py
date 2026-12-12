# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تاریخ شمسی (جلالی) — تبدیل و قالب‌بندی، بدون کتابخانهٔ خارجی
# Version: 1.43.0
# -------------------------------------------------------------------
"""تبدیل تاریخ میلادی به شمسی و قالب‌بندی آن برای نمایش در برنامه.

چرا ماژول جدا؟ تاریخ‌ها در سه جا نمایش داده می‌شوند (پنجرهٔ کاربران، لاگ ورود،
تاریخچهٔ چاپ و پنل اپراتورها). اگر هر جا خودش تبدیل کند، دیر یا زود یکی میلادی
می‌ماند. این‌جا یک قاعدهٔ واحد است: **همهٔ تاریخ‌های نمایشی شمسی‌اند** و با ارقام
فارسی نوشته می‌شوند.

نکته‌های مهم:
- زمان ذخیره‌شده در دیتابیس «وقت محلی همان کامپیوتر» است (``datetime.now()``)؛
  پس هیچ تبدیل منطقهٔ زمانی انجام نمی‌شود — فقط تقویم عوض می‌شود.
- الگوریتم تبدیل، الگوریتم استاندارد و آزمودهٔ جلالی است (بدون وابستگی اینترنتی).
- ورودی می‌تواند ``datetime``، رشتهٔ ISO (``2026-12-09T09:38:17``) یا
  ``YYYY-MM-DD HH:MM`` باشد؛ ورودی نامعتبر → «—» (هیچ‌وقت استثنا).
"""
from datetime import datetime

MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
WEEKDAYS = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_GREGORIAN_MONTH_DAYS = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def to_jalali(gy, gm, gd):
    """(سال، ماه، روز) میلادی → (سال، ماه، روز) شمسی."""
    gy2, gm2, gd2 = gy - 1600, gm - 1, gd - 1
    day_no = 365 * gy2 + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
    day_no += _GREGORIAN_MONTH_DAYS[gm2] + gd2
    if gm > 2 and ((gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0):
        day_no += 1
    day_no -= 79
    cycles, day_no = divmod(day_no, 12053)
    jy = 979 + 33 * cycles + 4 * (day_no // 1461)
    day_no %= 1461
    if day_no >= 366:
        jy += (day_no - 1) // 365
        day_no = (day_no - 1) % 365
    # شش ماه ۳۱ روز، پنج ماه ۳۰ روز و اسفند ۲۹/۳۰ روز
    month_days = (31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30)
    jm = 12
    for index, length in enumerate(month_days):
        if day_no < length:
            jm = index + 1
            break
        day_no -= length
    return jy, jm, day_no + 1


def fa_digits(text):
    """ارقام لاتین را فارسی می‌کند (برای نمایش)."""
    return str(text).translate(_FA_DIGITS)


def parse(value):
    """ورودی را به ``datetime`` تبدیل می‌کند؛ نامعتبر → None."""
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    text = str(value).strip().replace("T", " ").replace("٫", ".")
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                    "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:len(text)], pattern)
        except ValueError:
            continue
    # ISO با میکروثانیه یا منطقهٔ زمانی
    try:
        return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def format_date(value, dash="—"):
    """تاریخ شمسی کوتاه: ``۱۴۰۵/۰۹/۱۸``."""
    moment = parse(value)
    if moment is None:
        return dash
    jy, jm, jd = to_jalali(moment.year, moment.month, moment.day)
    return fa_digits(f"{jy:04d}/{jm:02d}/{jd:02d}")


def format_datetime(value, dash="—"):
    """تاریخ و ساعت شمسی: ``۱۴۰۵/۰۹/۱۸ — ۱۳:۰۸``."""
    moment = parse(value)
    if moment is None:
        return dash
    return f"{format_date(moment, dash)} — {fa_digits(moment.strftime('%H:%M'))}"


def format_long(value, dash="—"):
    """تاریخ شمسی خوانا: ``۱۸ آذر ۱۴۰۵``."""
    moment = parse(value)
    if moment is None:
        return dash
    jy, jm, jd = to_jalali(moment.year, moment.month, moment.day)
    return fa_digits(f"{jd} {MONTHS[jm - 1]} {jy}")


def weekday(value):
    """نام روز هفتهٔ شمسی."""
    moment = parse(value)
    if moment is None:
        return ""
    # دوشنبه=0 در پایتون؛ شنبه=0 در تقویم ایران
    return WEEKDAYS[(moment.weekday() + 2) % 7]


def now_text():
    """«الآن» به شمسی: ``۱۴۰۵/۰۹/۱۸ — ۱۳:۰۸``."""
    return format_datetime(datetime.now())


def timestamp():
    """زمان فعلی برای ذخیره در دیتابیس (میلادی و قابل مرتب‌سازی)."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
