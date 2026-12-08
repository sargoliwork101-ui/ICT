# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رندر متن‌های کاربر با متغیرهای مجاز ({serial}, {date}, {time}, …)
# Version: 1.20.1
# -------------------------------------------------------------------

# متغیرهای مجاز — خارج از این‌ها دست نخورده باقی می‌ماند (بدون eval و بدون format خطرناک)
ALLOWED_VARIABLES = ("serial", "date", "time", "status", "filename")


def known_variables():
    return list(ALLOWED_VARIABLES)


def render_template(template, context):
    """جایگزینی {variable} های مجاز با مقادیر context؛ بقیهٔ کروشه‌ها دست‌نخورده می‌مانند."""
    if not template:
        return ""
    out = str(template)
    for key, value in (context or {}).items():
        if key in ALLOWED_VARIABLES:
            out = out.replace("{" + key + "}", "" if value is None else str(value))
    return out
