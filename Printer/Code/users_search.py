# -------------------------------------------------------------------
# Project: ICT Printer
# Module: جستجوی کاربران — منطق خالص (بدون tkinter، کاملاً تست‌پذیر)
# Version: 1.31.14
# -------------------------------------------------------------------
"""جستجوی آنلاین در فهرست کاربران — خالص و مستقل از رابط گرافیکی.

چرا فایل جدا؟ `users_admin.py` به tkinter نیاز دارد و در تست‌های لینوکسی
import نمی‌شود. این ماژول فقط منطق «کدام ردیف با این عبارت جور است» را دارد
(قانون ۴: منطق خالص جدا از IO/رابط) و در ویندوز و لینوکس یکسان تست می‌شود.
"""

import auth
import dedup
import jalali
import permissions as perms

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize(text):
    """متن را برای جستجو یکدست می‌کند: کوچک‌حروفی، ارقام فارسی/عربی → لاتین، فاصله‌های تکراری.

    چرا؟ کاربر ممکن است «۱۲۳۴» بنویسد ولی کد در دیتابیس «1234» باشد؛ هر دو باید
    یکدیگر را پیدا کنند (همان قاعده‌ای که در پنل اپراتورها هم رعایت شده بود).
    """
    return " ".join(str(text or "").translate(_DIGITS).lower().split())


def haystack(user):
    """همهٔ ستون‌های یک کاربر در یک رشته — همان چیزی که کاربر در جدول می‌بیند."""
    return normalize(" ".join([
        str(user.get("username") or ""),
        str(user.get("role") or ""),
        str(auth.role_label(user.get("role") or "")),
        str(user.get("code") or ""),
        str(user.get("created_at") or ""),
        # همان چیزی که در جدول دیده می‌شود: تاریخ شمسی، آخرین ورود و خلاصهٔ تکرار
        # (اگر رابط از قبل متن آماده داده باشد، همان استفاده می‌شود)
        str(user.get("created_at_text")
            or jalali.format_date(user.get("created_at"))),
        str(user.get("last_login_text")
            or (jalali.format_datetime(user["last_login"]) if user.get("last_login") else "")),
        str(user.get("dedup_text")
            or dedup.summary(user.get("dedup_parts"))),
        str(perms.summary(user.get("permissions"), limit=2)),
        str(perms.summary(user.get("permissions"))),
    ]))


def filter_users(rows, query):
    """ردیف‌هایی که در **همهٔ** ستون‌ها با عبارت جستجو جور درمی‌آیند.

    ورودی: rows = فهرست دیکشنری‌های کاربر، query = متن جستجو (خالی = همه).
    خروجی: فهرست فیلترشده (ترتیب اصلی حفظ می‌شود).
    """
    needle = normalize(query)
    if not needle:
        return list(rows)
    return [user for user in rows if needle in haystack(user)]
