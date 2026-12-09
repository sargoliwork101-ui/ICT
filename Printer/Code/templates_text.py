# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رندر متن‌های کاربر با متغیرهای مجاز ({serial}, {date}, {time}, …)
# Version: 1.42.0
# -------------------------------------------------------------------

import re

# متغیرهای مجاز — خارج از این‌ها دست نخورده باقی می‌مانند (بدون eval و بدون format خطرناک)
ALLOWED_VARIABLES = ("serial", "date", "time", "status", "filename", "id",
                     "user", "username", "user_code")
_VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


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
        if key in allowed and key in ctx:
            value = ctx[key]
            return "" if value is None else str(value)
        return match.group(0)

    return _VAR_RE.sub(_sub, str(template))
