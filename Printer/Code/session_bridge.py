# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل نشست (ورود/خروج/تغییر رمز/بازیابی) برای رابط HTML — بدون tkinter و بدون webview
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان منطق پنجرهٔ ورود Tk (`login.py`) و «تغییر رمز» (`printer_app.change_password`).

چرا پل؟ صفحهٔ ورودِ HTML باید **همان** کاری را بکند که پنجرهٔ Tk می‌کرد؛ نه یک
منطق تازه. پس این‌جا فقط `auth.UserStore` و توابع `auth` صدا زده می‌شوند:
`verify_debug` · `remembered_username` · `remember_username` · `log_login_failure` ·
`log_event` · `set_password` · `reset_default_users`.

قانون ۶ (امنیت): هیچ رمزی نه در خروجی برمی‌گردد، نه در دیتابیس/لاگ ذخیره می‌شود؛
فقط نام کاربری، نوع رویداد و دلیل شکست (بدون رمز) ثبت می‌شوند.
"""
import os
import shutil
from datetime import datetime

import auth
import users_policy
import backup
import config
import jalali
import permissions as perms
import recovery_token

_LOGIN_FAILED = ("نام کاربری یا رمز عبور اشتباه است — چیدمان کیبورد (فارسی/انگلیسی) "
                 "و Caps Lock را چک کنید.")


import logging

logger = logging.getLogger(__name__)

class SessionBridge:
    """نشست کاربر برای رابط تازه: ورود، خروج، تغییر رمز خودِ کاربر و بازیابی دسترسی."""

    def __init__(self, db_path, store, login_required=True, recovery_token_path=None):
        self.db_path = str(db_path)
        self.store = store
        self.login_required = bool(login_required)
        # مسیر فایل توکن بازیابی؛ None یعنی مسیر پیش‌فرض (کنار برنامه) — برای تست قابل تزریق است
        self.recovery_token_path = recovery_token_path

    # ------------------------------------------------------------ کمکی
    def _log(self, username, action, actor="", detail=""):
        """ثبت رویداد حساب؛ خطای لاگ نباید عملیات اصلی را بشکند."""
        try:
            self.store.log_event(username, action, actor=actor, detail=detail)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass

    def profile(self, username, role=None, last_login=None):
        """پروفایل قابل‌نمایش کاربر (بدون هیچ دادهٔ محرمانه)."""
        user = self.store.get_user(username)
        if user is None:
            return None
        role = role or user["role"]
        previous = self.store.last_login(user["username"]) if last_login is None else last_login
        return {
            "username": user["username"],
            "role": role,
            "role_label": perms.role_label(role),
            "code": user["code"],
            "permissions": sorted(self.store.permissions_for(user["username"])),
            "dedup_parts": list(self.store.dedup_parts_for(user["username"])),
            "last_login": previous or "",
            "last_login_text": jalali.format_datetime(previous) if previous else "",
        }

    # ------------------------------------------------------------ وضعیت
    def status(self):
        """آنچه صفحهٔ ورود قبل از ورود لازم دارد."""
        return {
            "ok": True,
            "message": "",
            "login_required": self.login_required,
            # ۱.۶۶.۱۲۱: نام کاربری ادمین هرگز روی صفحهٔ ورود پیش‌پر نمی‌شود
            "remembered": users_policy.prefill_for_db(
                self.db_path, auth.remembered_username(self.db_path)),
            "version": config.APP_VERSION,
            "app_name": config.APP_NAME,
            "db_path": self.db_path,
        }

    # ------------------------------------------------------------ ورود/خروج
    def login(self, username, password):
        """ورود با همان منطق و همان پیام‌های پنجرهٔ Tk."""
        username = auth.normalize_username(username)
        role, reason = self.store.verify_debug(username, password)
        if role is None:
            self._log(username or "(خالی)", "login_fail", detail=reason or "")
            auth.log_login_failure(self.db_path, username, reason)
            return {"ok": False, "message": _LOGIN_FAILED, "reason": reason or ""}
        previous = self.store.last_login(username)       # قبل از ثبت ورود تازه
        user = self.profile(username, role=role, last_login=previous)
        canonical = user["username"] or username
        self._log(canonical, "login_ok")
        auth.remember_username(self.db_path, canonical)    # فقط نام کاربری، هرگز رمز
        return {"ok": True, "message": f"خوش آمدید {user['username']}", "user": user}

    def logout(self, username):
        username = auth.normalize_username(username)
        self._log(username, "logout")
        return {"ok": True, "message": "از حساب خارج شدید."}

    # ------------------------------------------------------------ تغییر رمز خودِ کاربر
    def change_own_password(self, username, old, new, confirm, can_manage_users=False):
        """همان قواعد `printer_app.change_password`:
        بدون مجوز مدیریت کاربران، رمز فعلی باید درست باشد؛ رمز تازه حداقل ۴ کاراکتر
        و با تکرارش یکسان."""
        username = auth.normalize_username(username)
        if not username or self.store.get_user(username) is None:
            return {"ok": False, "message": "کاربر پیدا نشد."}
        if not can_manage_users and self.store.verify(username, old) is None:
            return {"ok": False, "message": "رمز فعلی اشتباه است."}
        problem = auth.validate_password(new, confirm)
        if problem:
            return {"ok": False, "message": problem}
        if not self.store.set_password(username, new):
            return {"ok": False, "message": "تغییر رمز انجام نشد."}
        self._log(username, "password_change", actor=username, detail="خودش")
        return {"ok": True, "message": f"رمز «{username}» با موفقیت عوض شد."}

    # ------------------------------------------------------------ بازیابی دسترسی
    def _backup_file(self, dest_path):
        """کپی ایمن از دیتابیس (WAL-safe)؛ در حالت محلی اگر نشد، کپی سادهٔ فایل."""
        try:
            report = backup.create(self.db_path, dest_path)
            if report.get("ok"):
                return report["path"]
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        if backup.db.is_server_path(self.db_path):
            raise RuntimeError("ساخت نسخهٔ ایمن از دیتابیس سرور ناموفق بود.")
        shutil.copy2(self.db_path, dest_path)
        return dest_path

    def recover(self, token, token_path=None):
        """«رمز ادمین فراموش شده»: فقط با توکن معتبر `admin_recovery.token`.

        بدون توکنِ درست هیچ بازنشانی‌ای انجام نمی‌شود (امنیت — بازبینی ۲۰۲۶-۱۲-۱۳).
        تاریخچهٔ چاپ و تنظیمات پروژه دست‌نخورده می‌مانند؛ فقط رمزها عوض می‌شوند
        و توکن پس از هر بازیابی موفق چرخانده می‌شود تا دوباره مصرف نشود.
        """
        path = token_path if token_path is not None else self.recovery_token_path
        if not recovery_token.verify_token(token, path):
            return {"ok": False, "backup": "",
                    "message": "توکن بازیابی نامعتبر است. فایل admin_recovery.token "
                               "کنار برنامه را وارد کنید."}
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.abspath(f"{self.db_path}.bak-reset-{stamp}")
        try:
            self._backup_file(dest)
            self.store.reset_default_users()
            recovery_token.rotate_token(path)
            auth.log_login_startup(self.db_path)
        except Exception as exc:
            return {"ok": False, "message": f"بازنشانی انجام نشد: {exc}", "backup": ""}
        return {
            "ok": True,
            "backup": dest,
            "message": ("انجام شد ✅ — حساب‌ها به حالت اولیه بازنشانی شدند؛ "
                        "حالا با admin / admin وارد شوید و رمز را فوراً عوض کنید."),
        }
