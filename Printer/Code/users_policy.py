# -------------------------------------------------------------------
# Project: ICT Printer
# Module: سیاست «والد و فرزند» در مدیریت کاربران — منبع واحد هر دو رابط
# Version: 1.66.121
# -------------------------------------------------------------------
"""قاعدهٔ صاحب پروژه (۱.۶۶.۱۲۱) — در یک جا، برای هر دو رابط (Tk و WebView):

۱) **سقف دسترسی (والد و فرزند):** هر کسی که می‌تواند کاربر تعریف/ویرایش کند،
   فقط می‌تواند در **حد مجوزهای خودش** مجوز بدهد. مجوزی که خودش ندارد، به
   فرزندش هم نمی‌تواند بدهد.
۲) **قفل ادمین:** هیچ‌کس جز ادمین نمی‌تواند برای حساب ادمین تغییری بدهد
   (نقش، مجوز، نام، رمز، حذف).
۳) **نامرئی بودن ادمین:** حساب ادمین برای غیر ادمین نه در فهرست کاربران دیده
   می‌شود، نه در «اپراتورها»، نه به‌عنوان «آخرین کاربر» در صفحهٔ ورود.

پیش از این، این قواعد فقط در `ui_bridge.UsersBridge` (رابط تازه) پیاده شده بود؛
پنجرهٔ قدیمی Tk همین قواعد را **نداشت** و راهِ دور زدن بود (مثلاً تغییر رمز ادمین
یا دادن مجوزی که خودِ کاربر نداشت). این ماژول خالص است (بدون tkinter/دیتابیس
مستقیم) تا هر دو رابط از یک منطق بخوانند.
"""
import dedup
import permissions as perms
import users_view

ADMIN = "admin"

MSG_ADMIN_HIDDEN = "دسترسی به حساب ادمین مجاز نیست."
MSG_CREATE_ADMIN = "فقط ادمین می‌تواند حساب ادمین بسازد."
MSG_SET_ADMIN = "فقط ادمین می‌تواند نقش ادمین تعیین کند."
MSG_SELF_EDIT = "نمی‌توانید تنظیمات حساب خودتان را تغییر دهید."
MSG_SUBSET = "فقط می‌توانید در حد دسترسی‌های خودتان مجوز تعریف کنید."
MSG_EDIT_HIGHER = "نمی‌توانید کاربری با دسترسی بالاتر از خودتان را ویرایش کنید."
MSG_PASS_HIGHER = "نمی‌توانید رمز کاربری با دسترسی بالاتر از خودتان را تغییر دهید."
MSG_DELETE_HIGHER = "نمی‌توانید کاربری با دسترسی بالاتر از خودتان را حذف کنید."
MSG_NO_MANAGE = "برای مدیریت کاربران مجوز «مدیریت کاربران» لازم است."


def actor(store, current=None):
    """(ادمین است؟, مجوزهای مؤثر, اجازهٔ تغییر تشخیص تکرار) — همان منبع users_view."""
    return users_view.actor_context(store, current)


def _name(value):
    return str(value or "").strip()


def _same_user(first, second):
    return bool(_name(first)) and _name(first).lower() == _name(second).lower()


def target_user(store, username):
    """کاربر مقصد از دیتابیس (یا None) — هرگز استثنا نمی‌دهد."""
    name = _name(username)
    if not name or not hasattr(store, "get_user"):
        return None
    try:
        return store.get_user(name)
    except Exception:                      # دیتابیس قفل/خراب → «پیدا نشد»
        return None


def is_admin_user(user):
    return str((user or {}).get("role") or "") == ADMIN


def visible_rows(rows, is_admin):
    """فهرست کاربران برای نمایش؛ غیر ادمین هرگز ردیف ادمین را نمی‌بیند."""
    items = [row for row in (rows or []) if isinstance(row, dict)]
    if is_admin:
        return items
    return [row for row in items if not is_admin_user(row)]


def visible_usernames(store, current, rows):
    """نام‌های کاربری‌ای که کاربرِ جاری اجازهٔ دیدنشان را دارد."""
    is_admin, _permissions, _dedup_ok = actor(store, current)
    return [row.get("username") for row in visible_rows(rows, is_admin)]


def may_see_username(store, current, username):
    """آیا کاربرِ جاری اجازه دارد نام کاربری این شخص را ببیند؟ (ادمین: نه)"""
    if not _name(current):                 # حالت بدون کاربر (تست/پیش‌نمایش)
        return True
    is_admin, _permissions, _dedup_ok = actor(store, current)
    if is_admin:
        return True
    return not is_admin_user(target_user(store, username))


def prefill_username(store, username):
    """نام کاربری برای پیش‌پر کردن صفحهٔ ورود — نام ادمین هرگز نشان داده نمی‌شود."""
    name = _name(username)
    if not name:
        return ""
    if is_admin_user(target_user(store, name)):
        return ""
    return name


def hidden_usernames(store):
    """نام کاربری همهٔ حساب‌های ادمین (فقط برای غیر ادمین استفاده می‌شود)."""
    try:
        rows = store.list_users_detailed()
    except Exception:
        return set()
    return {_name(row.get("username")).lower()
            for row in (rows or []) if isinstance(row, dict) and is_admin_user(row)}


def mask_admin_mentions(rows, hidden, fields=("username", "actor", "detail"), mask="—"):
    """در لاگ‌ها، نام حساب ادمین برای غیر ادمین پوشانده می‌شود (بقیهٔ ردیف می‌ماند).

    صاحب پروژه: «نام کاربری و یوزر ادمین مجموعه هم نمی‌تونه هیچ کسی ببینه».
    """
    names = {str(name or "").strip().lower() for name in (hidden or ())}
    if not names:
        return rows
    out = []
    for row in rows or []:
        item = dict(row) if isinstance(row, dict) else row
        if isinstance(item, dict):
            for field in fields:
                value = item.get(field)
                if value is None:
                    continue
                text = str(value)
                lowered = text.strip().lower()
                if lowered in names:
                    item[field] = mask
                    continue
                for name in names:            # داخل متن توضیح هم پوشانده شود
                    if name and name in text.lower():
                        import re
                        item[field] = re.sub(re.escape(name), mask, text, flags=re.IGNORECASE)
                        text = str(item[field])
        out.append(item)
    return out


def prefill_for_db(db_path, username):
    """همان `prefill_username` ولی با مسیر دیتابیس (برای صفحهٔ ورود هر دو رابط)."""
    import auth                     # فقط همین‌جا لازم است (جلوگیری از حلقه)
    name = _name(username)
    if not name:
        return ""
    try:
        store = auth.UserStore(db_path)
    except Exception:               # دیتابیس در دسترس نیست → مثل قبل
        return name
    return prefill_username(store, name)


def _subset_problem(actor_perms, role, permissions, fallback=None):
    """مجوزهای خواسته‌شده باید زیرمجموعهٔ مجوزهای خودِ کاربر باشند."""
    raw = permissions if permissions is not None else fallback
    effective = perms.effective(role, raw)
    mine = set(actor_perms or ())
    missing = [key for key in perms.normalize(effective) if key not in mine]
    if not missing:
        return ""
    names = "، ".join(perms.label(key) for key in missing)
    return f"{MSG_SUBSET} (ندارید: {names})"


def _effective_of(user):
    return perms.effective((user or {}).get("role") or "", (user or {}).get("permissions"))


def _not_higher_than_actor(actor_perms, user):
    return _effective_of(user).issubset(set(actor_perms or ()))


def check_manage(store, current):
    """آیا این کاربر اصلاً اجازهٔ ورود به مدیریت کاربران دارد؟"""
    is_admin, actor_perms, _dedup_ok = actor(store, current)
    if is_admin or "manage_users" in actor_perms:
        return ""
    return MSG_NO_MANAGE


def check_create(store, current, role, permissions, dedup_parts=None):
    """ساخت کاربر تازه — خروجی: dict(ok, message, dedup_parts)."""
    is_admin, actor_perms, can_dedup = actor(store, current)
    role = _name(role) or "operator"
    if is_admin:
        return {"ok": True, "message": "", "dedup_parts": dedup_parts}
    denied = check_manage(store, current)
    if denied:
        return {"ok": False, "message": denied, "dedup_parts": dedup_parts}
    if role == ADMIN:
        return {"ok": False, "message": MSG_CREATE_ADMIN, "dedup_parts": dedup_parts}
    problem = _subset_problem(actor_perms, role, permissions)
    if problem:
        return {"ok": False, "message": problem, "dedup_parts": dedup_parts}
    return {"ok": True, "message": "",
            "dedup_parts": dedup_parts if can_dedup else list(dedup.DEFAULT)}


def check_update(store, current, username, role=None, permissions=None, dedup_parts=None):
    """ویرایش کاربر — خروجی: dict(ok, message, dedup_parts)."""
    is_admin, actor_perms, can_dedup = actor(store, current)
    name = _name(username)
    if is_admin:
        return {"ok": True, "message": "", "dedup_parts": dedup_parts}
    denied = check_manage(store, current)
    if denied:
        return {"ok": False, "message": denied, "dedup_parts": dedup_parts}
    if _same_user(name, current):
        return {"ok": False, "message": MSG_SELF_EDIT, "dedup_parts": dedup_parts}
    if _name(role) == ADMIN:
        return {"ok": False, "message": MSG_SET_ADMIN, "dedup_parts": dedup_parts}
    target = target_user(store, name)
    if is_admin_user(target):
        return {"ok": False, "message": MSG_ADMIN_HIDDEN, "dedup_parts": dedup_parts}
    if target and not _not_higher_than_actor(actor_perms, target):
        return {"ok": False, "message": MSG_EDIT_HIGHER, "dedup_parts": dedup_parts}
    next_role = _name(role) or ((target or {}).get("role") or "operator")
    fallback = (target or {}).get("permissions") if target else None
    problem = _subset_problem(actor_perms, next_role, permissions, fallback=fallback)
    if problem:
        return {"ok": False, "message": problem, "dedup_parts": dedup_parts}
    if not can_dedup and target is not None:
        dedup_parts = target.get("dedup_parts")       # دست‌نخورده می‌ماند
    return {"ok": True, "message": "", "dedup_parts": dedup_parts}


def check_password(store, current, username):
    """تغییر رمز — خروجی: پیام خطا یا رشتهٔ خالی."""
    is_admin, actor_perms, _dedup_ok = actor(store, current)
    name = _name(username)
    if is_admin:
        return ""
    denied = check_manage(store, current)
    if denied:
        return denied
    target = target_user(store, name)
    if is_admin_user(target):
        return MSG_ADMIN_HIDDEN
    if target and not _same_user(name, current) and not _not_higher_than_actor(actor_perms, target):
        return MSG_PASS_HIGHER
    return ""


def check_delete(store, current, username):
    """حذف کاربر — خروجی: پیام خطا یا رشتهٔ خالی."""
    is_admin, actor_perms, _dedup_ok = actor(store, current)
    name = _name(username)
    if _same_user(name, current):
        return "حساب خودتان را نمی‌توانید حذف کنید."
    if is_admin:
        return ""
    denied = check_manage(store, current)
    if denied:
        return denied
    target = target_user(store, name)
    if is_admin_user(target):
        return MSG_ADMIN_HIDDEN
    if target and not _not_higher_than_actor(actor_perms, target):
        return MSG_DELETE_HIGHER
    return ""
