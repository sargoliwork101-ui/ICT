# ------------------------------------------------------------------- 
# Project: ICT Printer
# Module: تأیید چاپ تکراری — سهمیهٔ روزانه + رمزِ تأییدکننده + دلیل (لاگ)
# Version: 1.66.37
# -------------------------------------------------------------------
"""دروازهٔ «چاپ تکراریِ تأییدشده» (درخواست مستقیم صاحب پروژه).

قرارداد:
- برای هر کاربر در تنظیمات کاربران یک **سهمیهٔ روزانه** تعیین می‌شود
  (``dup_quota_daily``)؛ صفر یعنی اصلاً این قابلیت را ندارد.
- هر لیبلِ تکراریِ PASS قبل از چاپ باید با **نام کاربری + رمزِ خودِ کاربرِ
  دارای سهمیه + دلیل (الزامی)** تأیید شود — سرپرست «در جریان» است و بعداً
  در لاگِ رویدادهای حساب قابلِ پیگیری است.
- **هر لیبل = یک واحد** از سهمیهٔ تأییدکننده؛ سهمیه «روزبه‌روز از صفر»
  (کلید شمارش شامل تاریخ روز است).
- مصرفِ واحد فقط با **چاپِ موفق** انجام می‌شود (چاپِ ناموفق سهمیه نمی‌سوزاند).
- رمز هرگز ذخیره/ثبت نمی‌شود؛ فقط با هشِ موجود تأیید می‌شود. شکست‌ها هم
  در لاگ می‌مانند (تلاشِ ناموفقِ تأیید).
"""
import threading
from datetime import date

import jalali

MAX_REASON = 200
_lock = threading.Lock()


def day_key(day=None):
    """کلیدِ روز: «YYYY-MM-DD» محلی — مرزِ صفرشدن سهمیه نیمه‌شب است."""
    return (day or date.today()).isoformat()


def quota_for(store, username):
    """سهمیهٔ روزانهٔ کاربر (۰ = بدون اجازه)."""
    user = store.get_user(username)
    if not user:
        return 0
    return int(user.get("dup_quota_daily") or 0)


def _used_key(username):
    """یک کلید ثابت برای هر کاربر؛ مقدار «روز:تعداد» — با عوض شدن روز صفر می‌شود."""
    return f"dup_used_{str(username).strip().lower()}"


def used_today(history, username, day=None):
    """تعداد لیبل تکراریِ مصرف‌شدهٔ امروزِ این کاربر."""
    day = day_key(day)
    raw = str(history.get_kv(_used_key(username), "") or "")
    stored_day, _sep, count = raw.partition(":")
    if stored_day != day:
        return 0
    try:
        return int(count)
    except ValueError:
        return 0


def _store_used(history, username, day, count):
    history.set_kv(_used_key(username), f"{day_key(day)}:{int(count)}")


def _log(store, username, action, actor="", detail=""):
    try:
        store.log_event(username, action, actor=actor or "", detail=str(detail or "")[:300])
    except Exception:          # لاگ نباید عملیات اصلی را بشکند
        pass


def authorize(store, history, username, password, reason, actor="", day=None):
    """تأییدِ یک لیبل تکراری — بدون مصرف واحد (مصرف با چاپِ موفق).

    خروجی: ``{"ok": True, "confirmer", "reason", "used", "limit"}``
    یا ``{"ok": False, "code", "message"}`` با پیام فارسیِ دیدنی.
    """
    reason = str(reason or "").strip()
    if not reason:
        return {"ok": False, "code": "reason",
                "message": "دلیلِ چاپ تکراری الزامی است — توضیح دهید چرا این لیبل دوباره لازم است."}
    reason = reason[:MAX_REASON]
    with _lock:
        role = store.verify(username, password)
        if not role:
            _log(store, str(username or "?"), "dup_denied", actor=actor,
                 detail="نام کاربری یا رمزِ تأییدکننده درست نیست")
            return {"ok": False, "code": "credentials",
                    "message": "نام کاربری یا رمزِ تأییدکننده درست نیست."}
        user = store.get_user(username) or {}
        confirmer = user.get("username") or str(username).strip()
        limit = int(user.get("dup_quota_daily") or 0)
        if limit <= 0:
            _log(store, confirmer, "dup_denied", actor=actor,
                 detail="سهمیهٔ چاپ تکراری ندارد")
            return {"ok": False, "code": "no_quota",
                    "message": (f"کاربر «{confirmer}» مجوزِ تأیید چاپ تکراری ندارد "
                                "(سهمیهٔ روزانهٔ او صفر است).")}
        used = used_today(history, confirmer, day=day)
        if used >= limit:
            _log(store, confirmer, "dup_denied", actor=actor,
                 detail=f"سهمیهٔ روزانه تمام شد ({used} از {limit})")
            return {"ok": False, "code": "exhausted",
                    "message": (f"سهمیهٔ امروزِ «{confirmer}» تمام شد — "
                                f"{jalali.fa_digits(used)} از {jalali.fa_digits(limit)} لیبل.")}
        return {"ok": True, "confirmer": confirmer, "reason": reason,
                "used": used, "limit": limit}


def consume(store, history, info, detail="", day=None):
    """بعد از چاپِ موفقِ تأییدشده: ۱ واحد + ثبت در لاگ رویدادهای حساب."""
    with _lock:
        used = used_today(history, info["confirmer"], day=day) + 1
        _store_used(history, info["confirmer"], day, used)
    _log(store, info["confirmer"], "dup_printed", actor=info["confirmer"],
         detail=f"چاپ شد — با تأیید سرپرست · {info.get('reason', '')} · {detail}")
    return used


def log_print_failed(store, info, detail=""):
    """مجوز گرفته شد ولی چاپ انجام نشد — واحد مصرف نمی‌شود؛ فقط در لاگ می‌ماند."""
    _log(store, info["confirmer"], "dup_print_failed", actor=info["confirmer"],
         detail=f"{info.get('reason', '')} · {detail}")


def status(store, history, username, day=None):
    """وضعیت سهمیهٔ امروزِ کاربر — برای پیام‌ها و رابط کاربری."""
    limit = quota_for(store, username)
    used = used_today(history, username, day=day)
    return {"limit": limit, "used": used,
            "remaining": max(0, limit - used),
            "allowed": limit > 0 and used < limit}
