# -------------------------------------------------------------------
# Project: ICT Printer
# Module: دلیلِ فارسیِ چاپ‌نشدن — خطای خام ویندوز ← یک جملهٔ گویا برای اپراتور
# Version: 1.66.78
# -------------------------------------------------------------------
"""خطاهای چاپ ویندوز (pywin32) متن‌های پراکنده و انگلیسی دارند؛ اپراتور خط
تولید باید در یک نگاه بفهمد «چرا لیبل نیامد». این ماژول فقط متن را ترجمه/دسته‌بندی
می‌کند: بدون tkinter، بدون دیتابیس، بدون چاپ (قانون ۴).

ترتیب قاعده‌ها مهم است (خاص‌تر ← عام‌تر). اگر هیچ قاعده‌ای نخورد، متن خام ولی
کوتاه‌شده برگردانده می‌شود تا اطلاعات برای عیب‌یابی گم نشود.
"""

import re

# (کلیدواژه‌ها، جملهٔ فارسی) — جست‌وجو بدون حساسیت به بزرگ/کوچکی حروف
_RULES = (
    (("no printers found", "no default printer", "printername", "پیدا نشد"),
     "پرینتری در ویندوز پیدا نشد — پرینتر انتخاب‌شده را بررسی کنید"),
    (("offline", "not available", "not ready", "not responding", "خاموش",
      "unavailable", "inaccessible"),
     "پرینتر خاموش یا در دسترس نیست — برق و کابل پرینتر را بررسی کنید"),
    (("out of paper", "paper out", "no paper", "paper empty", "کاغذ تمام"),
     "کاغذ تمام شده یا بارگذاری نشده است"),
    (("paper jam", "jammed", "jam"),
     "کاغذ در پرینتر گیر کرده است"),
    (("paper size", "form name", "paper width", "paper height", "devmode",
      "اندازهٔ کاغذ"),
     "اندازهٔ کاغذ با تنظیمات درایور نمی‌خواند — اندازهٔ لیبل را در تنظیمات بررسی کنید"),
    (("access is denied", "access denied", "privilege", "دسترسی"),
     "ویندوز اجازهٔ چاپ نداد (دسترسی) — با کاربر ادمین امتحان کنید"),
    (("spooler", "spool"),
     "سرویس چاپ ویندوز (Print Spooler) پاسخ نمی‌دهد — سرویس را ری‌استارت کنید"),
    (("timeout", "timed out", "wait operation"),
     "پرینتر به موقع پاسخ نداد — دوباره تلاش کنید"),
    (("کامل نوشته نشده",),
     "فایل گزارش هنوز کامل نوشته نشده است"),
    (("driver", "درایور"),
     "خطای درایور پرینتر — درایور را بررسی کنید"),
)

_FALLBACK_LIMIT = 140


def explain(error) -> str:
    """متن خطا (رشته یا استثنا) ← یک جملهٔ فارسیِ کوتاه و گویا."""
    if error is None:
        return "دلیل خطا مشخص نیست"
    raw = str(error).strip()
    if not raw:
        return "دلیل خطا مشخص نیست"
    lowered = raw.lower()
    for keywords, message in _RULES:
        for keyword in keywords:
            if keyword and keyword in lowered:
                return message
    # هیچ قاعده‌ای نخورد → متن خام ولی کوتاه (قابل عیب‌یابی، نه یک دیوار English)
    compact = re.sub(r"\s+", " ", raw)
    if len(compact) > _FALLBACK_LIMIT:
        compact = compact[:_FALLBACK_LIMIT].rstrip() + "…"
    return f"خطای چاپ: {compact}"
