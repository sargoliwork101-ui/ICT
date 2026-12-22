# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل رابط تازه (WebView2) ↔ منطق برنامه — بدون tkinter، بدون سرور، بدون مرورگر
# Version: 1.48.0
# -------------------------------------------------------------------
"""قلب «رابط مدرن»: هر کاری که پنجرهٔ HTML می‌خواهد، همین‌جا انجام می‌شود.

چرا این‌طور؟
- **بدون سرور:** pywebview یک شیء پایتونی را به‌عنوان `js_api` در اختیار صفحه می‌گذارد؛
  جاوااسکریپت `pywebview.api.save_user({...})` را صدا می‌زند و Promise می‌گیرد.
  هیچ پورتی باز نمی‌شود، هیچ HTTP‌ای نیست و مرورگر هم در کار نیست.
- **بدون منطق تکراری:** همان `auth.UserStore`، همان `permissions`، همان `dedup`، همان
  `users_search` که پنجرهٔ Tk استفاده می‌کند؛ فقط «نمایش» عوض شده است.
- **قابل تست:** هیچ tkinter/webview‌ای import نمی‌شود، پس در لینوکس هم تست می‌شود.

قرارداد خروجی: هر متد یک `dict` برمی‌گرداند که همیشه `ok` و `message` دارد و در
موفقیت، وضعیت کامل پنجره (`users`, فهرست نقش/مجوز/تکرار) را هم دارد تا رابط
بدون درخواست دوم خودش را تازه کند.
"""
import os
from datetime import datetime

import auth
import dedup
import permissions as perms
import users_search
import users_view


import logging

logger = logging.getLogger(__name__)

# ------------------------------------------------------- «آیا واقعاً ذخیره شد؟»
# ۱.۶۶.۱۱۷ (درخواست صاحب پروژه: «تغییرات را می‌دهم و ذخیره می‌زنم، ولی بعد از
# بستن و باز کردنِ برنامه برمی‌گردد»): دو چیز اضافه شد تا این حالت دیگر
# **بی‌صدا** نماند و دوباره رخ ندهد:
#   ۱) بازخوانیِ فوری از دیتابیس بعد از هر ذخیره: اگر مقداری که برگشت با
#      مقداری که خواستیم یکی نبود، پیام «ذخیره نشد» با نام همان فیلد و مسیرِ
#      فایل دیتابیس برمی‌گردد — نه پیام سبزِ «ذخیره شد».
#   ۲) یک خط گزارش در users_writes.log کنارِ دیتابیس برای هر ذخیره، تا اگر
#      روزی همین اتفاق افتاد بشود از روی فایل فهمید کجا نوشته شده است.
WRITE_LOG_NAME = "users_writes.log"
WRITE_LOG_MAX_BYTES = 512 * 1024
_FIELD_LABELS = {"role": "نقش", "code": "کد کاربر", "permissions": "سطح دسترسی",
                 "dedup_parts": "شناسهٔ تکرار", "dup_quota_daily": "سهمیهٔ چاپ تکراری",
                 "username": "نام کاربری", "exists": "خودِ کاربر"}


def _mismatch_message(field, path):
    """پیام روشنِ «ذخیره نشد» — نام فیلد + مسیر فایل، برای پیگیری."""
    return ("تغییرات ذخیره نشد — برنامه بعد از ذخیره دوباره از دیتابیس خواند و "
            "مقدار «%s» همان مقدار قبلی بود. فایل دیتابیس: %s"
            % (_FIELD_LABELS.get(field, field), path))


def _write_log_line(store, text):
    """یک خط در users_writes.log می‌نویسد؛ هر خطایی بی‌صدا رد می‌شود."""
    try:
        folder = os.path.dirname(str(getattr(store, "db_path", "") or ""))
        if not folder or not os.path.isdir(folder):
            return
        path = os.path.join(folder, WRITE_LOG_NAME)
        try:
            if os.path.getsize(path) > WRITE_LOG_MAX_BYTES:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    tail = handle.readlines()[-500:]
                with open(path, "w", encoding="utf-8") as handle:
                    handle.writelines(tail)
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("%s | %s\n" % (datetime.now().isoformat(timespec="seconds"), text))
    except Exception:                     # لاگ هرگز نباید کار اصلی را بشکند
        logger.debug("exception swallowed (A14)", exc_info=True)

class UsersBridge:
    """API پنجرهٔ «مدیریت کاربران» برای رابط HTML."""

    def __init__(self, store, current_user=None):
        self.store = store
        self.current_user = current_user or ""

    # ------------------------------------------------------------ کمکی‌ها
    def _payload(self, message="", ok=True):
        return users_view.payload(self.store, message, ok, current=self.current_user)

    def _log(self, username, action, detail=""):
        try:
            self.store.log_event(username, action, actor=self.current_user or "ui", detail=detail)
        except Exception:          # لاگ نباید عملیات اصلی را بشکند
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass

    @staticmethod
    def _clean(data):
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------ بازخوانی
    def _db_path(self):
        return str(getattr(self.store, "db_path", "") or "")

    def _verify_user(self, username, role=None, code=None, permissions=None,
                     dedup_parts=None, quota=None):
        """مقدار ذخیره‌شده را از دیتابیس بازمی‌خواند و با خواسته مقایسه می‌کند.

        خروجی: پیام فارسیِ «ذخیره نشد» یا رشتهٔ خالی اگر همه‌چیز سرِ جایش بود.
        هیچ خطایی پرتاب نمی‌کند (خواندنِ ناموفق = «چیزی برای گزارش نیست»).
        """
        try:
            saved = self.store.get_user(username)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            return ""
        if saved is None:
            return _mismatch_message("exists", self._db_path())
        if role is not None and str(saved.get("role") or "") != str(role).strip():
            return _mismatch_message("role", self._db_path())
        if code is not None and (saved.get("code") or "") != auth.normalize_code(code):
            return _mismatch_message("code", self._db_path())
        if permissions is not None and str(saved.get("role")) != "admin":
            # نقش ادمین همیشه همهٔ مجوزها را دارد، پس متنِ ستون معنادار نیست
            if set(saved.get("permissions") or []) != set(perms.normalize(permissions)):
                return _mismatch_message("permissions", self._db_path())
        if dedup_parts is not None:
            if list(saved.get("dedup_parts") or []) != list(dedup.normalize(dedup_parts)):
                return _mismatch_message("dedup_parts", self._db_path())
        if quota is not None:
            try:
                wanted = auth.parse_quota(quota)
            except (ValueError, TypeError):
                wanted = None
            if wanted is not None and int(saved.get("dup_quota_daily") or 0) != int(wanted):
                return _mismatch_message("dup_quota_daily", self._db_path())
        return ""

    def _password_guard(self, target_name):
        """قواعدِ تغییر رمزِ یک کاربر — همان قواعدِ دکمهٔ قدیمیِ «تغییر رمز».

        خروجی: پیام فارسیِ «مجاز نیست» یا رشتهٔ خالی اگر مجاز باشد.
        ۱.۶۶.۱۱۸: چون رمز حالا همراهِ «ذخیره» نوشته می‌شود، همین قفل‌ها هم
        باید در همان مسیر رعایت شوند (وگرنه ادغام یک راهِ دور زدن می‌شد).
        """
        is_admin, actor_perms, _can_dedup = self._actor()
        if is_admin:
            return ""
        target = self._target_user(target_name)
        if target and target.get("role") == "admin":
            return "دسترسی به حساب ادمین مجاز نیست."
        if target and target_name.lower() != (self.current_user or "").strip().lower():
            target_perms = perms.effective(target.get("role") or "",
                                          target.get("permissions"))
            if not target_perms.issubset(actor_perms):
                return "نمی‌توانید رمز کاربری با دسترسی بالاتر از خودتان را تغییر دهید."
        return ""

    def _apply_password(self, username, password, confirm):
        """ذخیرهٔ رمزِ تازه + آزمونِ همان لحظه؛ خروجی: پیام خطا یا رشتهٔ خالی.

        اگر رمز داده نشده باشد (کادرها خالی)، هیچ کاری انجام نمی‌شود و رمزِ
        فعلی دست‌نخورده می‌ماند — همین «خالی = تغییر نده» جلوی پاک‌شدنِ
        ناخواستهٔ رمز را می‌گیرد.
        """
        typed = str(password or "")
        if not typed.strip():
            return ""
        problem = auth.validate_password(typed, str(confirm if confirm is not None
                                                   else typed))
        if problem:
            return problem
        guard = self._password_guard(username)
        if guard:
            return guard
        try:
            self.store.set_password(username, typed)
            if self.store.verify(username, typed):
                return ""
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
        return ("رمز ذخیره نشد — بعد از تغییر، همان رمز تازه در دیتابیس پذیرفته نشد. "
                "فایل دیتابیس: %s" % self._db_path())

    def _log_write(self, action, username, ok, message):
        """خطِ گزارشِ ذخیره (رفعِ عیب) — هرگز کار اصلی را نمی‌شکند."""
        _write_log_line(self.store, "%s | actor=%s target=%s ok=%s | %s | db=%s"
                        % (action, self.current_user or "-", username or "-",
                           bool(ok), (message or "").replace("\n", " "), self._db_path()))

    # ------------------------------------------------------------ خواندن
    def snapshot(self):
        """همهٔ چیزی که پنجره برای رندر لازم دارد."""
        return self._payload()

    def list_users(self, query=""):
        """جستجوی آنلاین با همان منطق پنجرهٔ Tk (`users_search.filter_users`)."""
        data = self._payload()
        rows = data["users"]
        shown = users_search.filter_users(rows, query or "")
        data["visible"] = [row["username"] for row in shown]
        data["query"] = query or ""
        data["total"] = len(rows)
        return data

    def role_defaults(self, role):
        """مجوزهای پیش‌فرض یک نقش (برای وقتی کاربر در فرم نقش را عوض می‌کند)."""
        return {"ok": True, "role": role, "permissions": list(perms.defaults_for(role))}

    # ------------------------------------------------------------ نوشتن
    def _actor(self):
        return users_view.actor_context(self.store, self.current_user)

    def _target_user(self, username):
        if not username or not hasattr(self.store, "get_user"):
            return None
        return self.store.get_user(username)

    def create_user(self, data=None):
        data = self._clean(data)
        is_admin, actor_perms, can_dedup = self._actor()
        role = (data.get("role") or "operator").strip()
        req_perms = data.get("permissions")
        dedup_parts = data.get("dedup_parts")
        if not is_admin:
            if role == "admin":
                return self._payload("فقط ادمین می‌تواند حساب ادمین بسازد.", False)
            eff_req = perms.effective(role, req_perms)
            if not eff_req.issubset(actor_perms):
                return self._payload("فقط می‌توانید در حد دسترسی‌های خودتان مجوز تعریف کنید.", False)
            if not can_dedup:
                dedup_parts = list(dedup.DEFAULT)
        ok, message = self.store.create_user(
            data.get("username", ""), data.get("password", ""), role,
            code=data.get("code", ""), permissions=req_perms,
            dedup_parts=dedup_parts,
            dup_quota_daily=data.get("dup_quota_daily"))
        if ok:
            # ۱.۶۶.۱۱۷: همان لحظه از دیتابیس بازخوانی می‌شود؛ «سبزِ دروغ» نداریم
            problem = self._verify_user(
                auth.normalize_username(data.get("username", "")), role=role,
                code=data.get("code", ""), permissions=req_perms,
                dedup_parts=dedup_parts, quota=data.get("dup_quota_daily"))
            if problem:
                ok, message = False, problem
        self._log_write("create_user", data.get("username", ""), ok, message)
        if ok:
            self._log(data.get("username", ""), "user_create",
                      detail="نقش: %s · شناسهٔ تکرار: %s · سهمیهٔ چاپ تکراری: %s" % (
                          auth.role_label(role),
                          dedup.summary(dedup_parts),
                          data.get("dup_quota_daily") or "۰"))
        return self._payload(message, ok)

    def update_user(self, data=None):
        data = self._clean(data)
        old_name = (data.get("username") or "").strip()
        new_name = data.get("new_username")
        is_admin, actor_perms, can_dedup = self._actor()
        role = data.get("role")
        req_perms = data.get("permissions")
        dedup_parts = data.get("dedup_parts")
        if not is_admin:
            if old_name.lower() == (self.current_user or "").strip().lower():
                return self._payload("نمی‌توانید تنظیمات حساب خودتان را تغییر دهید.", False)
            target = self._target_user(old_name)
            if target and target.get("role") == "admin":
                return self._payload("دسترسی به حساب ادمین مجاز نیست.", False)
            if (role or "").strip() == "admin":
                return self._payload("فقط ادمین می‌تواند نقش ادمین تعیین کند.", False)
            if target:
                target_perms = perms.effective(target.get("role") or "", target.get("permissions"))
                if not target_perms.issubset(actor_perms):
                    return self._payload("نمی‌توانید کاربری با دسترسی بالاتر از خودتان را ویرایش کنید.", False)
            next_role = (role or (target.get("role") if target else "operator")).strip()
            eff_req = perms.effective(next_role, req_perms if req_perms is not None
                                      else (target.get("permissions") if target else None))
            if not eff_req.issubset(actor_perms):
                return self._payload("فقط می‌توانید در حد دسترسی‌های خودتان مجوز تعریف کنید.", False)
            if not can_dedup and target is not None:
                dedup_parts = target.get("dedup_parts")
        # ۱.۶۶.۱۱۸ (درخواست صاحب پروژه: ادغام «ذخیره» و «تغییر رمز»):
        # اگر کادرهای رمز پر باشند، رمز هم با همین یک کلیک عوض می‌شود.
        # ترتیب عمدی است: اول اعتبارِ رمز سنجیده می‌شود (طول/تکرار)، بعد نوشته
        # می‌شود، و اگر رمز نوشته نشد **هیچ‌کدام** از تنظیمات ذخیره نمی‌شود؛
        # پس هیچ‌وقت حالتِ «نصفه» پیش نمی‌آید.
        password = data.get("password")
        password_note = ""
        password_error = self._apply_password(old_name, password, data.get("confirm"))
        if password_error:
            self._log_write("update_user", old_name, False, password_error)
            return self._payload(password_error, False)
        if str(password or "").strip():
            password_note = " · رمز هم عوض شد"
        ok, message = self.store.update_user(
            old_name, role=role, code=data.get("code"),
            permissions=req_perms, dedup_parts=dedup_parts,
            current_user=self.current_user, new_username=new_name,
            dup_quota_daily=data.get("dup_quota_daily"))
        if ok:
            # ۱.۶۶.۱۱۷: بازخوانیِ فوری — اگر مقدارِ ذخیره‌شده با خواسته یکی نبود،
            # پیام روشنِ «ذخیره نشد» برمی‌گردد (قبلاً پیام سبز داده می‌شد و
            # تغییر بعد از بستنِ برنامه «برمی‌گشت»).
            target_after = (str(new_name).strip() if new_name and str(new_name).strip()
                            else old_name)
            problem = self._verify_user(
                target_after, role=role, code=data.get("code"),
                permissions=req_perms, dedup_parts=dedup_parts,
                quota=data.get("dup_quota_daily"))
            if problem:
                ok, message = False, problem
        if ok and password_note:
            message = "تغییرات و رمز جدید ذخیره شد."
        self._log_write("update_user", old_name, ok, message)
        if ok:
            shown_name = str(new_name).strip() if new_name and str(new_name).strip() else old_name
            rename_note = f" · تغییر نام از «{old_name}»" if shown_name != old_name else ""
            # مقدار واقعِ ذخیره‌شده (نه مقدارِ خامِ ورودی — «دست نخوردن» هم دیده شود)
            target_now = self._target_user(shown_name) or {}
            quota_now = target_now.get("dup_quota_daily")
            quota_note = str(quota_now) if quota_now is not None else "—"
            role_now = target_now.get("role") if target_now.get("role") else (role or "")
            dedup_now = (target_now.get("dedup_parts")
                         if "dedup_parts" in target_now else dedup_parts)
            self._log(shown_name, "user_update",
                      detail="نقش: %s · شناسهٔ تکرار: %s · سهمیهٔ تکراری: %s%s" % (
                          auth.role_label(role_now),
                          dedup.summary(dedup_now),
                          quota_note,
                          rename_note))
            if password_note:
                # رویدادِ جداگانهٔ «تغییر رمز» حفظ می‌شود تا سابقهٔ امنیتی همان
                # باشد که بود؛ فقط دیگر لازم نیست دکمهٔ جداگانه‌ای زده شود.
                self._log(shown_name, "password_change", detail="همراه با ذخیرهٔ تنظیمات")
        return self._payload(message, ok)

    def change_password(self, data=None):
        data = self._clean(data)
        target_name = (data.get("username") or "").strip()
        is_admin, actor_perms, _can_dedup = self._actor()
        if not is_admin:
            target = self._target_user(target_name)
            if target and target.get("role") == "admin":
                return self._payload("دسترسی به حساب ادمین مجاز نیست.", False)
            if target and target_name.lower() != (self.current_user or "").strip().lower():
                target_perms = perms.effective(target.get("role") or "", target.get("permissions"))
                if not target_perms.issubset(actor_perms):
                    return self._payload("نمی‌توانید رمز کاربری با دسترسی بالاتر از خودتان را تغییر دهید.", False)
        password = data.get("password", "")
        confirm = data.get("confirm", password)
        problem = auth.validate_password(password, confirm)
        ok = False if problem else bool(self.store.set_password(target_name, password))
        if ok:
            self._log(target_name, "password_change")
            # ۱.۶۶.۱۱۷: رمزِ تازه همان لحظه آزموده می‌شود؛ اگر «عوض شد» ولی
            # رمزِ تازه کار نکند، پیام روشن برمی‌گردد (نه سبزِ دروغ).
            try:
                if not self.store.verify(target_name, password):
                    ok = False
                    problem = ("رمز ذخیره نشد — بعد از تغییر، همان رمز تازه در "
                               "دیتابیس پذیرفته نشد. فایل دیتابیس: %s" % self._db_path())
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
        self._log_write("change_password", target_name, ok,
                        problem or ("رمز عوض شد." if ok else "تغییر رمز انجام نشد."))
        return self._payload(problem or ("رمز عوض شد." if ok else "تغییر رمز انجام نشد."), ok)

    def delete_user(self, data=None):
        data = self._clean(data)
        username = (data.get("username") or "").strip()
        is_admin, actor_perms, _can_dedup = self._actor()
        if not is_admin:
            target = self._target_user(username)
            if target and target.get("role") == "admin":
                return self._payload("دسترسی به حساب ادمین مجاز نیست.", False)
            if target:
                target_perms = perms.effective(target.get("role") or "", target.get("permissions"))
                if not target_perms.issubset(actor_perms):
                    return self._payload("نمی‌توانید کاربری با دسترسی بالاتر از خودتان را حذف کنید.", False)
        ok, message = self.store.delete_user(username, current_user=self.current_user or None)
        if ok:
            self._log(username, "user_delete")
            # ۱.۶۶.۱۱۷: حذف هم بازخوانی می‌شود — «حذف شد» یعنی واقعاً نیست
            try:
                if self.store.get_user(username) is not None:
                    ok = False
                    message = _mismatch_message("exists", self._db_path())
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
        self._log_write("delete_user", username, ok, message)
        return self._payload(message, ok)
