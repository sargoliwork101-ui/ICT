# -------------------------------------------------------------------
# Project: ICT Printer
# Module: نمایش کاربران — یک منبع داده، چند مصرف‌کننده (Tk / پیش‌نمایش / رابط وب)
# Version: 1.42.1
# -------------------------------------------------------------------
"""«آنچه رابط باید ببیند» را در یک تابع جمع می‌کند.

چرا؟ قبلاً همین ساختار فقط داخل `Preview/preview_server.py` بود. با آمدن رابط
تازهٔ دسکتاپ (۱.۳۸.۰) اگر دوباره نوشته می‌شد، دو نسخه از یک منطق می‌داشتیم و
دیر یا زود واگرا می‌شدند. حالا هر دو (و هر مصرف‌کنندهٔ بعدی) از همین‌جا می‌خوانند.

این ماژول خالص است: نه tkinter، نه webview، نه HTTP. فقط مدل منطقی + تاریخ شمسی.
"""
import dedup
import jalali
import permissions as perms


def decorate(rows):
    """تاریخ‌ها و متن‌های آماده برای نمایش را به هر ردیف اضافه می‌کند (شمسی، تکرار)."""
    for row in rows:
        row["created_at_text"] = jalali.format_date(row.get("created_at"))
        row["last_login_text"] = (jalali.format_datetime(row["last_login"])
                                  if row.get("last_login") else "—")
        row["dedup_parts"] = list(row.get("dedup_parts") or [])
        row["dedup_text"] = dedup.summary(row["dedup_parts"])
    return rows


def payload(store, message="", ok=True, current=None):
    """وضعیت کامل پنجرهٔ کاربران: کاربران + فهرست‌های نقش/مجوز/تکرار."""
    rows = decorate(store.list_users_detailed())
    data = {
        "ok": ok,
        "message": message,
        "users": rows,
        "admins": store.count_admins(),
        "roles": list(perms.ROLES),
        "role_labels": dict(perms.ROLE_LABELS),
        "defaults_by_role": {role: list(perms.defaults_for(role)) for role in perms.ROLES},
        "permissions_catalog": [{"key": key, "label": label} for key, label in perms.CATALOG],
        "dedup_catalog": [{"key": key, "label": label} for key, label in dedup.CATALOG],
        "dedup_default": list(dedup.DEFAULT),
        "default_operator_permissions": list(perms.DEFAULT_OPERATOR),
    }
    if current is not None:
        data["current"] = current
    return data
