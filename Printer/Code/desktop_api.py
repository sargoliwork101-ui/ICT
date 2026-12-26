# -------------------------------------------------------------------
# Project: ICT Printer
# Module: API یکپارچهٔ رابط تازه (نشست + مجوزها + همهٔ پل‌ها) — بدون tkinter، بدون webview، بدون سرور
# Version: 1.48.0
# -------------------------------------------------------------------
"""یک شیء برای JavaScript: `pywebview.api.<method>(...)`.

چرا یک کلاس؟ `js_api` در pywebview فقط متدهای یک شیء را در معرض می‌گذارد. این لایه
همهٔ پل‌های خالص (`session_bridge`, `watch_bridge`, `history_bridge`, `settings_bridge`,
`position_bridge`, `driver_bridge`, `logs_bridge`, `main_bridge`, `ui_bridge`) را پشت
یک درگاه واحد جمع می‌کند و دو قانون را روی **همهٔ** متدها اعمال می‌کند:

  ۱) تا وقتی کاربر وارد نشده، هیچ متدی جز متدهای نشست کار نمی‌کند (`auth_required`).
  ۲) هر متد مجوز خودش را از `permissions` می‌گیرد (`denied`) — همان قفل‌های
     `_apply_role` در پنجرهٔ Tk.

دیالوگ‌های بومی (انتخاب پوشه/فایل) از بیرون تزریق می‌شوند تا این لایه هیچ وابستگی‌ای
به webview نداشته باشد و در لینوکس هم تست شود. هیچ رمزی این‌جا ذخیره یا لاگ نمی‌شود.
"""
import functools
import os
import threading
import time

import auth
import backup
import config
import db
import db_setup
import default_templates
import driver_bridge
import history_bridge
import logs_bridge
import main_bridge
import permissions as perms
import position_bridge
import printing
import app_core
import dup_auth
import jalali
import session_bridge
import token_bridge
import settings_bridge
import storage
import theme
import ui_bridge
import watch_bridge
import witness_bridge
import witness_store

_LOGIN_FIRST = "برای این کار باید وارد حساب خود شوید."
_ADMIN_ONLY = "پشتیبان‌گیری و بازگردانی فقط با حساب ادمین ممکن است."


import logging

logger = logging.getLogger(__name__)

def _denied(key):
    return (f"دسترسی «{perms.label(key)}» برای حساب شما فعال نیست. "
            "از ادمین بخواهید در بخش «کاربران» آن را فعال کند.")


def _requires_auth(func):
    """بدون نشست باز، هیچ کاری انجام نمی‌شود."""
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        if self._user is None:
            return {"ok": False, "auth_required": True, "message": _LOGIN_FIRST}
        return func(self, *args, **kwargs)
    return wrapper


def _requires(key):
    """قفل مجوز: همان `self.can(...)` در پنجرهٔ Tk."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            if self._user is None:
                return {"ok": False, "auth_required": True, "message": _LOGIN_FIRST}
            if key not in self._permissions():
                return {"ok": False, "denied": True, "message": _denied(key)}
            return func(self, *args, **kwargs)
        return wrapper
    return decorator


def _admin_only(func):
    """پشتیبان‌گیری/بازگردانی: فقط نقش ادمین (حتی با همهٔ مجوزهای اپراتور)."""
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        if self._user is None:
            return {"ok": False, "auth_required": True, "message": _LOGIN_FIRST}
        if self._user.get("role") != "admin":
            return {"ok": False, "denied": True, "message": _ADMIN_ONLY}
        return func(self, *args, **kwargs)
    return wrapper


class DesktopApi:
    """درگاه واحد رابط تازه به منطق برنامه."""

    def __init__(self, db_path, folder_picker=None, save_picker=None, open_picker=None,
                 printer_module=None, watcher_factory=None, login_required=None,
                 recovery_token_path=None):
        self.db_path = str(db_path)
        self._recovery_token_path = recovery_token_path
        # ۱.۴۷.۰: اولین اجرا ← دیتابیس خودش ساخته می‌شود؛ اجرای بعدی ← همان استفاده می‌شود
        self.database = db_setup.ensure_database(self.db_path)
        if not self.database.get("ok"):
            raise RuntimeError(f"دیتابیس باز نشد ({self.db_path}): {self.database.get('message', 'خطای نامشخص')}")
        self._history = storage.PrintHistory(self.db_path)
        try:
            import backup as _backup_mod
            _ab_on = self._history.get_kv("auto_backup_enabled", "1") != "0"
            _ab_hrs = int(self._history.get_kv("auto_backup_interval_hours", "24") or 24)
            _backup_mod.ensure_daily_backup(self.db_path, enabled=_ab_on, interval_hours=_ab_hrs)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        self._store = auth.UserStore(self.db_path)
        self._login_required = bool(config.LOGIN_REQUIRED if login_required is None
                                    else login_required)
        self._session = session_bridge.SessionBridge(self.db_path, self._store,
                                                     self._login_required,
                                                     recovery_token_path=recovery_token_path)
        self._folder_picker = folder_picker
        self._save_picker = save_picker
        self._open_picker = open_picker
        self._printer_module = printer_module or printing
        self._watcher_factory = watcher_factory
        self._lock = threading.RLock()
        self._duplicate_attempt_lock = threading.Lock()
        self._duplicate_attempts = {}
        self._duplicate_window_topmost = None
        self._user = None
        self._token_challenge = None      # ۱.۶۶.۱۳۵: چالشِ فعالِ «ورود با کد گوشی»
        self._main = None
        self._users = None
        self._watch = None
        self._history_bridge = None
        self._settings = None
        self._position = None
        self._driver = None
        self._logs = None
        self._witness = None
        if not self._login_required:
            # همان رفتار Tk با LOGIN_REQUIRED = False: ورود خودکار با حساب ادمین
            self._open_session(self._session.profile("admin"))

    # ============================================================ نشست
    def _permissions(self):
        return set(self._user["permissions"]) if self._user else set()

    def _open_session(self, user):
        """ساخت پل‌های این نشست روی همان دیتابیس و شروع پایش خودکار."""
        with self._lock:
            self._close_session(logout=False)
            self._user = dict(user)
            self._main = main_bridge.MainBridge(
                self._history, username=user["username"], role=user["role"], code=user["code"],
                permissions=list(user["permissions"]), folder_picker=self._folder_picker,
                printer_module=self._printer_module)
            self._users = ui_bridge.UsersBridge(self._store, current_user=user["username"])
            # ۱.۴۴.۰: انبار شاهد باید پیش از پایش ساخته شود تا چاپ خودکار بتواند
            # بارکد روی برد را با «بارکد قطعهٔ» نمونه‌ها تطبیق دهد.
            self._witness = witness_bridge.WitnessBridge(
                witness_store.WitnessStore(self.db_path), self._main,
                printer_module=self._printer_module)
            self._watch = watch_bridge.WatchBridge(
                self._main, self._store, printer_module=self._printer_module,
                watcher_factory=self._watcher_factory, witness_bridge=self._witness)
            self._history_bridge = history_bridge.HistoryBridge(self._history)
            self._settings = settings_bridge.SettingsBridge(self._history, self._main)
            # ۱.۴۳.۰: پیش‌نمایش/جایگاه برگهٔ کد شاهد هم از همان هندسه استفاده می‌کند
            self._position = position_bridge.PositionBridge(
                self._main, printer_module=self._printer_module,
                witness_bridge=self._witness)
            self._driver = driver_bridge.DriverBridge(self._main)
            self._logs = logs_bridge.LogsBridge(self._store, self._history,
                                                current_user=user["username"])
            self._watch.start(mark_existing=True)

    def _close_session(self, logout=True):
        """توقف پایش، ثبت خروج و بستن پل‌های نشست."""
        with self._lock:
            if self._watch is not None:
                self._watch.stop()
            if logout and self._user:
                self._session.logout(self._user["username"])
            self._user = None
            self._main = self._users = self._watch = None
            self._history_bridge = self._settings = None
            self._position = self._driver = self._logs = self._witness = None

    def _refresh_session(self):
        """پس از ویرایش کاربرِ خودِ نشست، پروفایل و مجوزها دوباره از دیتابیس خوانده می‌شوند."""
        with self._lock:
            if self._user is None:
                return
            fresh = self._session.profile(self._user["username"],
                                          last_login=self._user.get("last_login", ""))
            if fresh is None:
                return
            self._user = fresh
            self._main.set_user(fresh["username"], fresh["role"], fresh["code"],
                                fresh["permissions"])
            self._users.current_user = fresh["username"]
            self._logs.current_user = fresh["username"]

    def app_state(self):
        """وضعیت نشست + تم؛ صفحه با همین یکی تصمیم می‌گیرد چه نشان دهد."""
        user = self._user
        data = self._session.status()
        data.update({
            "authenticated": user is not None,
            "user": dict(user) if user else None,
            # فقط مجوزهای واقعیِ کاربر (کلیدِ نبوده = False) — همان منطق `can()` در Tk
            "can": {key: True for key in perms.KEYS if key in self._permissions()} if user else {},
            "ui_zoom": settings_bridge.display_zoom(self._history, "ui_zoom", 75, 150),
            "preview_zoom": settings_bridge.display_zoom(self._history, "preview_zoom", 50, 200),
            # ۱.۶۶.۱۴۰: حالت سبک از همان لحظهٔ ورود اعمال می‌شود
            "ui_lite": settings_bridge.ui_lite(self._history),
            "theme": theme.current_name(),
            "theme_css": settings_bridge.theme_css(theme.current_name()),
            # کلید کلی «نمونه‌های شاهد» — تب فقط وقتی روشن باشد دیده می‌شود (۱.۴۲.۰)
            "witness_enabled": witness_bridge.is_enabled(self._history),
        })
        return data

    # ---------------------------------------------- ورود ادمین با کد ۴ رقمیِ گوشی
    def _admin_username(self):
        """نام کاربریِ حساب ادمین (بی‌صدا؛ هیچ‌جا در رابط نشان داده نمی‌شود)."""
        try:
            for name, role in self._store.list_users():
                if role == "admin":
                    return name
        except Exception:
            pass
        return "admin"

    def token_info(self):
        """وضعیت «ورود با کد گوشی» — قبل از ورود هم خواندنی است (برای دکمهٔ صفحهٔ ورود)."""
        return {"ok": True, "token": token_bridge.state(self._history)}

    def token_challenge(self):
        """ساختِ چالشِ ۴ رقمی برای اپ گوشی؛ ۶۰ ثانیه و یک‌بارمصرف."""
        state = token_bridge.state(self._history)
        if not state["enabled"]:
            return {"ok": False, "message": "ورود با کد گوشی در تنظیمات خاموش است."}
        if not state["key_found"]:
            return {"ok": False, "message": state["key_hint"]}
        if token_bridge.is_locked(self._history):
            return {"ok": False,
                    "message": "به‌خاطر تلاش‌های ناموفق، ورود با کد "
                               f"{token_bridge.lock_remaining(self._history)} ثانیه قفل است."}
        challenge = token_bridge.new_challenge()
        self._token_challenge = {"value": challenge,
                                 "expires": time.time() + token_bridge.CHALLENGE_SECONDS}
        return {"ok": True, "challenge": challenge, "seconds": token_bridge.CHALLENGE_SECONDS,
                "hint": "این کد را در اپ گوشی بزنید و پاسخ ۴ رقمی را این‌جا وارد کنید."}

    def token_login(self, challenge, code):
        """پذیرشِ پاسخِ اپ گوشی و بازکردنِ نشستِ ادمین."""
        state = token_bridge.state(self._history)
        if not state["enabled"]:
            return {"ok": False, "message": "ورود با کد گوشی در تنظیمات خاموش است."}
        pending = self._token_challenge
        if not pending:
            return {"ok": False,
                    "message": "اول دکمهٔ «ورود با کد گوشی» را بزنید تا کدِ چالش ساخته شود."}
        if time.time() > pending["expires"]:
            self._token_challenge = None
            return {"ok": False, "message": "کدِ چالش منقضی شد — دوباره بگیرید."}
        if token_bridge.ascii_digits(challenge) != pending["value"]:
            return {"ok": False, "message": "چالش عوض شده است — دوباره بگیرید."}
        if token_bridge.is_locked(self._history):
            return {"ok": False,
                    "message": f"{token_bridge.lock_remaining(self._history)} ثانیه قفل است."}
        key_text = token_bridge.read_key()
        if not key_text:
            return {"ok": False, "message": token_bridge.key_hint()}
        if not token_bridge.verify_response(key_text, pending["value"], code):
            count, lock = token_bridge.register_failure(self._history)
            if lock:
                return {"ok": False, "message": "کد اشتباه است — ورود با کد یک دقیقه قفل شد."}
            return {"ok": False,
                    "message": f"کد اشتباه است (خطای {count} از {token_bridge.MAX_FAILS})."}
        token_bridge.reset_failures(self._history)
        self._token_challenge = None
        user = self._session.profile(self._admin_username())
        if not user:
            return {"ok": False, "message": "حساب ادمین پیدا نشد."}
        self._open_session(user)
        try:
            self._store.log_event(user["username"], "login_ok", detail="admin token")
        except Exception:
            pass
        return {"ok": True,
                "message": f"ورود ادمین با کد گوشی — خوش آمدید {user['username']}",
                "user": dict(self._user), "state": self.app_state()}

    def login(self, username, password):
        # ۱.۶۶.۱۳۵: در حالت «فقط کد گوشی»، رمزِ ادمین بسته است (بقیهٔ کاربران عادی‌اند)
        if token_bridge.is_token_only(self._history):
            if auth.normalize_username(username) == auth.normalize_username(self._admin_username()):
                return {"ok": False,
                        "message": "ورود ادمین فقط با کد گوشی است — دکمهٔ «ورود با کد گوشی» را بزنید."}
        result = self._session.login(username, password)
        if not result.get("ok"):
            return result
        self._open_session(result["user"])
        return {"ok": True, "message": result["message"], "user": dict(self._user),
                "state": self.app_state()}

    @_requires_auth
    def logout(self):
        self._close_session(logout=True)
        return {"ok": True, "message": "از حساب خارج شدید.", "state": self.app_state()}

    @_requires_auth
    def change_own_password(self, data=None):
        data = data if isinstance(data, dict) else {}
        return self._session.change_own_password(
            self._user["username"], data.get("old", ""), data.get("new", ""),
            data.get("confirm", ""), can_manage_users="manage_users" in self._permissions())

    def recover_access(self, data=None):
        """«رمز ادمین فراموش شده» — قبل از ورود هم در دسترس است (صفحهٔ ورود).

        ورودی: {"token": "..."} از فایل admin_recovery.token؛ بدون توکن معتبر رد می‌شود.
        """
        data = data if isinstance(data, dict) else {}
        if self._user is not None:
            self._close_session(logout=True)
        return self._session.recover(data.get("token"))

    def shutdown(self):
        """بستن برنامه: توقف پایش و ثبت خروج (مثل بستن پنجرهٔ Tk)."""
        if self._user is not None:
            self._close_session(logout=True)
        return {"ok": True, "message": "برنامه بسته شد."}

    # ============================================================ چاپ (پنجرهٔ اصلی)
    @_requires_auth
    def print_state(self):
        data = self._main.state()
        # ۱.۴۶.۰: تیک «زیرپوشه‌ها» در صفحهٔ چاپ هم دیده می‌شود
        data["recursive"] = watch_bridge.watch_recursive(self._main.history)
        return data

    @_requires("printer")
    def refresh_printers(self):
        # ۱.۶۶.۱۴۰: «تازه‌سازی» یعنی کش را دور بریز و واقعاً از ویندوز بخوان
        self._main.invalidate_printers()
        self._main.printer_names(force=True)
        return dict(self._main.state(), message="فهرست پرینترها تازه شد.")

    @_requires("printer")
    def choose_printer(self, name):
        self._main.invalidate_printers()
        result = self._main.choose_printer(name)
        if result.get("ok"):
            self._watch.restart()
        return result

    @_requires("folder")
    def watch_set_recursive(self, on=None):
        """تیک «زیرپوشه‌های این مسیر هم بررسی شوند» (۱.۴۶.۰) — همان لحظه اعمال می‌شود."""
        if self._main is None:
            return {"ok": False, "message": "نشستی باز نیست — دوباره وارد شوید."}
        try:
            value = watch_bridge.set_watch_recursive(self._main.history, on)
        except Exception as exc:            # ذخیرهٔ تنظیم نباید رابط را بشکند
            return {"ok": False, "message": f"ثبت تیک زیرپوشه‌ها ممکن نشد: {exc}"}
        if self._watch is not None:
            try:
                self._watch.restart()
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        message = ("از حالا هر گزارش تازه در زیرپوشه‌های این مسیر هم بررسی و چاپ می‌شود."
                   if value else "از حالا فقط خودِ همین پوشه بررسی می‌شود.")
        return {"ok": True, "recursive": value, "message": message}

    @_requires("folder")
    def pick_folder(self):
        result = self._main.pick_folder()
        if result.get("ok"):
            self._watch.restart()
        return result

    @_requires("folder")
    def set_folder(self, path):
        result = self._main.set_folder(path)
        if result.get("ok"):
            self._watch.restart()
        return result

    @_requires("folder")
    def open_folder(self):
        return self._main.open_folder()

    @_requires("folder")
    def open_print_log(self):
        return self._driver.open_print_log()

    @_requires("templates")
    def set_datetime_mode(self, mode=None):
        """۱.۴۸.۰: «تاریخ و ساعت: مثل حالا / شمسی و فارسی» از صفحهٔ چاپ."""
        return self._main.set_datetime_mode(mode)

    @_requires("templates")
    def save_templates(self, data=None):
        return self._main.save_templates(data)

    @_requires("print")
    def print_test(self, kind, template=None, font=None, style=None):
        """``template``/``font``/``style`` اختیاری‌اند: رابط «همان چیزی که می‌بیند» را
        می‌فرستد (۱.۴۲.۱، سبک در ۱.۴۵.۰)."""
        return self._main.print_test(kind, template=template, font=font, style=style)

    @_requires("print")
    def print_test_text(self, text=None, font=None):
        return self._main.print_test_text(text=text, font=font)

    @_requires_auth
    def _report_path(self, path):
        """اعتبارسنجی مسیرِ فایل داخل پوشهٔ گزارش‌ها → ``(real, خطا یا None)``."""
        path = str(path or "").strip()
        folder = (self._main.folder or "").strip()
        if not folder:
            return "", "پوشهٔ گزارش‌ها تنظیم نشده است."
        real = os.path.realpath(path)
        root = os.path.realpath(folder)
        if not (real == root or real.startswith(root + os.sep)):
            return "", "مسیرِ فایل خارج از پوشهٔ گزارش‌هاست."
        if not os.path.isfile(real) or not real.lower().endswith(".txt"):
            return "", "فایلِ گزارش پیدا نشد یا معتبر نیست."
        return real, None

    def set_duplicate_dialog_topmost(self, visible=True):
        """فراخوانی پنجرهٔ اصلی برنامه به لایهٔ بالایی ویندوز برای مودال تکراری."""
        if self._user is None:
            return {"ok": False, "auth_required": True, "message": _LOGIN_FIRST}
        handler = self._duplicate_window_topmost
        if not callable(handler):
            return {"ok": False, "message": "کنترل پنجرهٔ بومی در این محیط در دسترس نیست."}
        try:
            return {"ok": bool(handler(bool(visible)))}
        except Exception as exc:
            logger.debug("duplicate modal topmost failed", exc_info=True)
            return {"ok": False, "message": str(exc)}

    def duplicate_print(self, path, username="", password="", reason="", attempt_id=None):
        """چاپِ تکراریِ «تأییدشده» (درخواست مستقیم صاحب پروژه).

        شرط‌ها (هر سه با هم): رمزِ کاربرِ دارای سهمیهٔ روزانهٔ بیشتر از صفر،
        سهمیهٔ باقی‌ماندهٔ امروز، و دلیلِ الزامی. هر لیبل ۱ واحد سهمیه مصرف
        می‌کند و فقط با چاپِ موفق؛ همه در لاگِ رویدادهای حساب ثبت می‌شود.
        """
        if self._main is None or self._user is None:
            return {"ok": False, "message": _LOGIN_FIRST}
        real, error = self._report_path(path)
        if error:
            return {"ok": False, "message": error}
        actor = (self._user.get("username") or "")
        info = dup_auth.authorize(self._store, self._history, username, password,
                                  reason, actor=actor)
        if not info.get("ok"):
            return {"ok": False, "message": info.get("message", "تأیید انجام نشد."),
                    "code": info.get("code", "")}
        if self._watch is None:
            return {"ok": False, "message": "پل پایش در دسترس نیست."}
        attempt_key = str(attempt_id or "").strip()
        prior_attempts = None
        if attempt_key:
            with self._duplicate_attempt_lock:
                prior_attempts = int(self._duplicate_attempts.get(attempt_key, 0))
                if prior_attempts >= 2:
                    return {"ok": False, "code": "retry_limit", "attempts_used": prior_attempts,
                            "retry_allowed": False,
                            "message": "برای این گزارش، چاپ اولیه و یک تلاش دوباره انجام شده است؛ تلاش دیگری مجاز نیست."}
                self._duplicate_attempts[attempt_key] = prior_attempts + 1
                if len(self._duplicate_attempts) > 1000:
                    oldest = next(iter(self._duplicate_attempts))
                    self._duplicate_attempts.pop(oldest, None)
        result, parsed, event = self._watch.process_duplicate(real, info)
        filename = (parsed or {}).get("filename") or os.path.basename(real)
        printer_failed = (result == app_core.RESULT_FAILED
                          and bool((parsed or {}).get("print_error"))
                          and int((parsed or {}).get("print_completed", 0) or 0) == 0)
        if attempt_key and result != app_core.RESULT_PRINTED and not printer_failed:
            # شکستِ جزئی یعنی یک یا چند لیبل واقعاً به پرینتر ارسال شده؛ آن را
            # دوباره نمی‌فرستیم تا چاپ تکراری/اضافی ساخته نشود.
            with self._duplicate_attempt_lock:
                self._duplicate_attempts[attempt_key] = 2
        attempts_used = (self._duplicate_attempts.get(attempt_key, 0) if attempt_key else None)
        if result == app_core.RESULT_PRINTED:
            used = dup_auth.consume(self._store, self._history, info,
                                    detail=f"{filename} · {real}")
            remaining = max(0, int(info["limit"]) - used)
            message = (f"تکراری چاپ شد — {jalali.fa_digits(used)} از "
                       f"{jalali.fa_digits(info['limit'])} سهمیهٔ امروزِ "
                       f"«{info['confirmer']}»")
            return {"ok": True, "result": result, "used": used,
                    "limit": info["limit"], "remaining": remaining,
                    "confirmer": info["confirmer"], "attempts_used": attempts_used,
                    "retry_allowed": bool(attempt_key and attempts_used < 2),
                    "message": message, "event": event}
        dup_auth.log_print_failed(self._store, info, detail=f"{filename} · {result}")
        return {"ok": False, "result": result, "attempts_used": attempts_used,
                "retry_allowed": bool(printer_failed and attempt_key and attempts_used < 2),
                "message": (event or {}).get("message") or "چاپِ تکراری انجام نشد.",
                "event": event}

    @_requires_auth
    def duplicate_declined(self, path):
        """کاربر در پنجرهٔ «تأیید چاپ تکراری» زد «خیر» — بدون چاپ، فقط لاگ.

        (درخواست صاحب پروژه، ۱.۶۶.۴۰: «اگر خیر زد ... رد شده» + «فقط لاگشو
        باید درست ثبت کنه».) رویداد در `account_events` با کلید
        ``dup_declined`` ثبت می‌شود؛ چاپی در کار نیست و سهمیه‌ای مصرف نمی‌شود.
        """
        if self._main is None or self._user is None:
            return {"ok": False, "message": _LOGIN_FIRST}
        real, error = self._report_path(path)
        if error:
            return {"ok": False, "message": error}
        filename = os.path.basename(real)
        actor = (self._user.get("username") or "")
        try:
            self._store.log_event(
                actor, "dup_declined", actor=actor,
                detail=f"{filename} — بدون تأیید رد شد؛ چاپی انجام نشد")
        except Exception:
            return {"ok": False, "message": "ثبت در لاگ ناموفق بود."}
        return {"ok": True, "message": "رد شد — چاپی انجام نشد."}

    @_requires_auth
    def duplicate_quota(self):
        """سهمیهٔ تأییدِ تکراریِ امروزِ کاربرِ واردشده (درخواست صاحب پروژه:
        کاربر باید بداند چند تأیید دیگر می‌تواند تکرار کند)."""
        if self._main is None or self._user is None:
            return {"ok": False, "message": _LOGIN_FIRST}
        username = (self._user.get("username") or "")
        return {"ok": True, "username": username,
                **dup_auth.status(self._store, self._history, username)}

    # ============================================================ پایش خودکار
    @_requires_auth
    def watch_status(self):
        return self._watch.status()

    @_requires_auth
    def watch_events(self, since=0):
        return self._watch.events(since)

    # ============================================================ تاریخچه
    @_requires("history")
    def history_list(self, search="", days=None):
        return self._history_bridge.list(search, days=days)

    @_requires("history")
    def history_barcode(self, barcode=""):
        return self._history_bridge.barcode(barcode)

    @_requires("history")
    def history_fail_lines(self, barcode=""):
        """گزارش درون‌برنامه‌ای خطاهای هر بارکد (هر خطای یکتا یک ردیف)."""
        return self._history_bridge.fail_lines(barcode)

    @_requires("history")
    def history_stats(self):
        return self._history_bridge.stats()

    @_requires("manage_users")
    def history_clear(self):
        if not self._user or self._user.get("role") != "admin":
            return {"ok": False, "message": "فقط ادمین می‌تواند تاریخچه را پاک کند."}
        return self._history_bridge.clear()

    @_requires("export_csv")
    def export_csv(self):
        if self._save_picker is None:
            return {"ok": False, "message": "انتخاب مسیر ذخیره در دسترس نیست."}
        try:
            path = self._save_picker(default_name=history_bridge.HistoryBridge.default_export_name(),
                                     extension=".csv", directory=os.path.dirname(self.db_path))
        except Exception as exc:
            return {"ok": False, "message": f"انتخاب مسیر ممکن نشد: {exc}"}
        if not path:
            return {"ok": False, "message": "انتخابی انجام نشد."}
        return self._history_bridge.export_csv(path)

    # ============================================================ تنظیمات
    @_requires_auth
    def default_templates_state(self):
        return {"ok": True, "templates": default_templates.read(self._history)}

    def _is_admin(self):
        """آیا کاربرِ نشست ادمین است؟ (۱.۶۶.۱۳۸ — تنظیمِ ورود با کد فقط برای ادمین)"""
        return (self._user or {}).get("role") == "admin"

    @_requires("settings")
    def settings_state(self):
        data = self._settings.state()
        if isinstance(data, dict) and not self._is_admin():
            data.pop("admin_token", None)
        return data

    @_requires("settings")
    def settings_save(self, payload=None):
        if (isinstance(payload, dict) and "admin_token_mode" in payload
                and not self._is_admin()):
            return {"ok": False,
                    "message": "تنظیمِ «ورود ادمین با کد گوشی» فقط با حساب ادمین "
                               "قابل تغییر است."}
        role = (self._user or {}).get("role")
        result = self._settings.save(payload, role=role)
        # ۱.۴۶.۰: تیک «زیرپوشه‌ها» عوض شد ← پایش خودکار با تنظیم تازه از نو راه می‌افتد
        if isinstance(result, dict) and result.get("watch_restart") and self._watch is not None:
            try:
                self._watch.restart()
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        return result

    @_requires("settings")
    def settings_canvas_hint(self, paper_w="", paper_h="", canvas_w="", canvas_h=""):
        return self._settings.canvas_hint(paper_w, paper_h, canvas_w, canvas_h)

    # ============================================================ پشتیبان (فقط ادمین)
    @_admin_only
    def backup_create(self):
        if self._save_picker is None:
            return {"ok": False, "message": "انتخاب مسیر ذخیره در دسترس نیست."}
        try:
            path = self._save_picker(default_name=backup.default_name(), extension=".db",
                                     directory=os.path.dirname(self.db_path))
        except Exception as exc:
            return {"ok": False, "message": f"انتخاب مسیر ممکن نشد: {exc}"}
        if not path:
            return {"ok": False, "message": "انتخابی انجام نشد."}
        return self._settings.backup_create(path)

    @_admin_only
    def backup_pick(self):
        """انتخاب فایل پشتیبان و بررسی محتوای آن (بدون بازگردانی)."""
        if self._open_picker is None:
            return {"ok": False, "message": "انتخاب فایل در دسترس نیست."}
        try:
            path = self._open_picker(extension=".db", directory=os.path.dirname(self.db_path))
        except Exception as exc:
            return {"ok": False, "message": f"انتخاب فایل ممکن نشد: {exc}"}
        if not path:
            return {"ok": False, "message": "انتخابی انجام نشد."}
        return self._settings.backup_inspect(path)

    @_admin_only
    def backup_restore(self, path):
        path = str(path or "").strip()
        if not path:
            return {"ok": False, "message": "فایل پشتیبانی انتخاب نشده است."}
        result = self._settings.backup_restore(path)
        if not result.get("ok"):
            return result
        # نشست بسته می‌شود تا کاربر با دیتابیس تازه دوباره وارد شود
        self._close_session(logout=True)
        result["state"] = self.app_state()
        return result

    # ============================================================ دیتابیس (فقط ادمین)
    @_admin_only
    def db_state(self):
        """وضعیت تب «دیتابیس» (حالت فعلی + فیلدها)."""
        return db.state()

    @_admin_only
    def db_test(self, cfg=None):
        """«تست اتصال» — بدون ذخیرهٔ هیچ چیزی."""
        return db.test_connection(cfg)

    @_admin_only
    def db_probe(self, target="server", cfg=None):
        """شمارش جدول‌ها/ردیف‌های سرور مقصد — قبل از تأیید بازنویسی."""
        return db.probe(cfg)

    @_admin_only
    def db_migrate(self, target="server", cfg=None, backup=True):
        """انتقال به سرور یا بازگشت به محلی — با بک‌آپ و ادغام (۱.۶۶.۵۶)."""
        return db.migrate(target, cfg=cfg, backup=backup)

    # ============================================================ جایگاه چاپ
    @_requires("preview")
    def position_preview(self, kind="pass", x=None, y=None, template=None,
                         sample_id=None, code="", font_px=None, style=None, render_mode=None):
        return self._position.preview(kind, x, y, template, sample_id, code, font_px, style, render_mode)

    @_requires("preview")
    def position_commit(self, kind="pass", x=None, y=None, sample_id=None, code="",
                        font_px=None, style=None, render_mode=None, copies=None):
        """جایگاه (و در صورت ارسال، فونتِ) همان کادر را ذخیره می‌کند.

        ۱.۴۳.۱: فونت فقط با مجوز «متن و فونت» ذخیره می‌شود؛ کاربری که این مجوز را
        ندارد همچنان می‌تواند جایگاه را ثبت کند (فونتش دست‌نخورده می‌ماند).
        """
        note = ""
        font_permission = "witness" if kind == "witness" else "templates"
        if font_px is not None and font_permission not in self._permissions():
            font_px = None
            note = " (فونت فقط با مجوز «متن و فونت» ذخیره می‌شود)"
        if font_permission not in self._permissions():
            render_mode = None
            style = None
            copies = None
        result = self._position.commit(kind, x, y, sample_id, code, font_px, style, render_mode, copies)
        if note and isinstance(result, dict) and result.get("ok"):
            result["message"] = str(result.get("message", "")) + note
        return result

    @_requires("preview")
    def position_nudge(self, kind="pass", direction="", fine=False, x=None, y=None,
                       sample_id=None, code="", font_px=None, style=None):
        return self._position.nudge(kind, direction, fine, x, y, sample_id, code, font_px,
                                    style)

    @_requires("print")
    def position_print(self, kind="pass", x=None, y=None, template=None,
                       sample_id=None, code="", font_px=None, style=None, elements=None, render_mode=None, copies=None):
        """چاپ با جایگاه/فونت/سبک/المان‌های فعلیِ روی صفحه — بدون هیچ ذخیره‌ای (۱.۴۲.۰ / ۱.۶۲.۲)."""
        return self._position.print_current(kind, x, y, template, sample_id, code, font_px,
                                            style, elements=elements, render_mode=render_mode, copies=copies)

    @_requires_auth
    def position_preview_elements(self, kind="pass", elements=None, sample_id=None, code=""):
        """پیش‌نمایش زندهٔ طراح چندالمانی (۱.۶۰.۰).

        ۱.۶۶.۵۴: نوع «شاهد» با مجوز `witness` باز می‌شود؛ بقیهٔ انواع مجوز
        «پیش‌نمایش جایگاه» می‌خواهند.
        """
        if str(kind or "").strip().lower() == "witness":
            if "witness" not in self._permissions():
                return {"ok": False, "denied": True, "message": _denied("witness")}
        elif "preview" not in self._permissions():
            return {"ok": False, "denied": True, "message": _denied("preview")}
        return self._position.preview_elements(kind, elements, sample_id, code)

    @_requires_auth
    def position_save_elements(self, kind="pass", elements=None, reference_id=None, sample_id=None, code=""):
        """ذخیرهٔ المان‌های مستقل روی لیبل (۱.۶۰.۰)."""
        is_witness = str(kind or "").strip().lower() == "witness"
        needed = "witness" if is_witness else "templates"
        if needed not in self._permissions():
            return {"ok": False, "denied": True, "message": _denied(needed)}
        if is_witness and "print" not in self._permissions():
            return {"ok": False, "denied": True, "message": _denied("print")}
        return self._position.save_elements(kind, elements, reference_id, sample_id, code)

    # ============================================================ نمونه‌های شاهد
    @_requires("witness")
    def witness_list(self, search=""):
        return self._witness.list(search)

    @_requires("witness")
    def witness_save(self, data=None):
        return self._witness.save(data)

    @_requires("witness")
    def witness_copy(self, sample_id=None, code=""):
        return self._witness.copy(sample_id, code)

    @_requires("witness")
    def witness_delete(self, sample_id=None, code=""):
        return self._witness.delete(sample_id, code)

    @_requires("witness")
    def witness_print(self, sample_id=None, code="", template=None, font_px=None, style=None, render_mode=None):
        return self._witness.print_sheet(sample_id, code, template=template, font_px=font_px,
                                         style=style, render_mode=render_mode)

    @_requires("witness")
    def witness_by_barcode(self, barcode=""):
        """۱.۴۴.۰: خواندن بارکد لیبل نمونهٔ شاهد → پیدا کردن همان کد (بارکدخوان/چسباندن)."""
        return self._witness.by_barcode(barcode)

    @_requires("witness")
    def witness_set_barcode(self, sample_id=None, code="", barcode=None):
        """۱.۴۴.۰: ثبت کردن «بارکد قطعه» برای همان کد شاهد."""
        return self._witness.set_barcode(sample_id, code, barcode)

    @_requires("witness")
    def witness_set_font(self, sample_id=None, code="", font_px=None):
        """۱.۴۳.۱: فونت برگهٔ همان کد (از پنجرهٔ پیش‌نمایش یا فرم)."""
        return self._witness.set_font(sample_id, code, font_px)

    @_requires("witness")
    def witness_set_style(self, sample_id=None, code="", style=None):
        """۱.۴۵.۰: سبک متن برگهٔ همان کد (ضخیم/مورب/زیرخط/خط‌خورده)."""
        return self._witness.set_style(sample_id, code, style)

    # ============================================================ تنظیمات درایور
    @_requires("driver_settings")
    def driver_summary(self):
        return self._driver.summary()

    @_requires("driver_settings")
    def driver_action(self, name):
        return self._driver.action(name)

    # ============================================================ لاگ ورود
    @_requires("manage_users")
    def login_log(self, search="", action="", only_me=False):
        return self._logs.login_events(search, action, only_me)

    @_requires("manage_users")
    def log_user_profile(self, username="", days=None):
        """۱.۴۷.۰ و ۱.۵۳.۰: پروندهٔ کامل یک کاربر با پشتیبانی فیلتر زمانی (days)."""
        if self._user and self._user.get("role") != "admin":
            target = self._store.get_user(username) if username else None
            if target and target.get("role") == "admin":
                return {"ok": False, "message": "دسترسی به حساب ادمین مجاز نیست."}
        return self._logs.user_profile(username, days=days)

    @_requires("manage_users")
    def logs_clear(self):
        if not self._user or self._user.get("role") != "admin":
            return {"ok": False, "message": "فقط ادمین می‌تواند لاگ رویدادها را پاک کند."}
        return self._logs.clear()

    @_requires("manage_users")
    def database_info(self):
        """۱.۴۷.۰: وضعیت دیتابیس — اولین بار ساخته شد یا از موجود استفاده می‌شود."""
        return self.database

    # ============================================================ کاربران
    @_requires("manage_users")
    def snapshot(self):
        data = self._users.snapshot()
        data["session"] = self.app_state()
        return data

    @_requires("manage_users")
    def list_users(self, query=""):
        data = self._users.list_users(query)
        data["session"] = self.app_state()
        return data

    @_requires("manage_users")
    def role_defaults(self, role):
        return self._users.role_defaults(role)

    @_requires("manage_users")
    def create_user(self, data=None):
        result = self._users.create_user(data)
        result["session"] = self.app_state()
        return result

    @_requires("manage_users")
    def update_user(self, data=None):
        result = self._users.update_user(data)
        self._refresh_session()
        result["session"] = self.app_state()
        return result

    @_requires("manage_users")
    def change_password(self, data=None):
        result = self._users.change_password(data)
        result["session"] = self.app_state()
        return result

    @_requires("manage_users")
    def delete_user(self, data=None):
        result = self._users.delete_user(data)
        result["session"] = self.app_state()
        return result
