# -------------------------------------------------------------------
# Project: ICT Printer
# Module: نمایش کاربران — یک منبع داده، چند مصرف‌کننده (Tk / پیش‌نمایش / رابط وب)
# Version: 1.48.0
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


def actor_context(store, current=None):
    """نقش و مجوزهای کاربرِ جاری را برای اعمال محدودیت‌های مدیریت کاربران برمی‌گرداند.

    اگر ``current`` خالی باشد (حالت تست/پیش‌نمایش بدون کاربر جاری)، رفتار ادمین دارد.
    """
    name = (current or "").strip()
    if not name:
        return True, perms.ALL, True
    user = store.get_user(name) if hasattr(store, "get_user") else None
    if not user:
        return False, frozenset(), False
    role = user.get("role") or ""
    is_admin = role == "admin"
    eff = perms.effective(role, user.get("permissions"))
    can_dedup = is_admin or ("manage_users_dedup" in eff)
    return is_admin, eff, can_dedup


def payload(store, message="", ok=True, current=None):
    """وضعیت کامل پنجرهٔ کاربران: کاربران + فهرست‌های نقش/مجوز/تکرار."""
    is_admin, actor_perms, can_dedup = actor_context(store, current)
    rows = decorate(store.list_users_detailed())
    if not is_admin:
        # ۱.۵۹.۰: حساب ادمین به هیچ کاربری جز خود ادمین نشان داده نمی‌شود
        rows = [row for row in rows if row.get("role") != "admin"]
    allowed_roles = list(perms.ROLES) if is_admin else [r for r in perms.ROLES if r != "admin"]
    data = {
        "ok": ok,
        "message": message,
        "users": rows,
        "admins": store.count_admins() if is_admin else 0,
        "roles": allowed_roles,
        "role_labels": dict(perms.ROLE_LABELS),
        "defaults_by_role": {role: list(perms.defaults_for(role)) for role in allowed_roles},
        "permissions_catalog": [{"key": key, "label": label} for key, label in perms.CATALOG],
        "dedup_catalog": [{"key": key, "label": label} for key, label in dedup.CATALOG],
        "dedup_default": list(dedup.DEFAULT),
        "default_operator_permissions": list(perms.DEFAULT_OPERATOR),
        "actor_is_admin": is_admin,
        "actor_permissions": list(perms.normalize(actor_perms)),
        "can_change_dedup": can_dedup,
    }
    if current is not None:
        data["current"] = current
    return data
