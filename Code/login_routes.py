# -------------------------------------------------------------------
# Project: ICT Analyzer Pro
# Module: login_routes — لایهٔ وب ماژول ورود (Blueprint + نگهبان دسترسی)
# Version: 27.23
# -------------------------------------------------------------------
"""مسیرهای ورود/خروج و محافظت از کل برنامه.

این ماژول فقط «اتصال» است: منطق رمز در ``auth_store.py`` و تنظیمات در
``login_config.py`` است. برای اضافه‌کردن به برنامهٔ اصلی کافی است در
``app.py`` این دو خط را بعد از ساخت ``app`` و ``db`` اضافه کنید::

    import login_routes
    login_routes.install_login(app, db, app_version=APP_VERSION)

چون پرچم ``enabled`` پیش‌فرض خاموش است، هیچ رفتاری از برنامه تغییر نمی‌کند
تا زمانی که آگاهانه روشن شود.
"""

from __future__ import annotations

import hmac
import logging
import secrets
import time
from dataclasses import dataclass
from datetime import timedelta
from functools import wraps
from typing import Callable, Optional
from urllib.parse import urlencode, urlsplit

from flask import (
    Blueprint,
    jsonify,
    redirect,
    render_template,
    request,
    session,
)

from auth_store import (
    MAX_PASSWORD_LENGTH,
    MAX_USERNAME_LENGTH,
    LoginThrottle,
    User,
    UserStore,
    write_audit,
)
from login_config import LoginConfig, load_config

logger = logging.getLogger(__name__)

SERVICE_NAME = "ICT Analyzer Pro"
SERVICE_SUBTITLE = "سامانه تحلیل گزارش‌های تست ICT"

GENERIC_LOGIN_ERROR = "نام کاربری یا رمز عبور اشتباه است."
LOCKED_ERROR = "تلاش‌های ناموفق زیاد بوده است. کمی بعد دوباره امتحان کنید."
SESSION_EXPIRED_ERROR = "نشست شما منقضی شده است. دوباره وارد شوید."


# ---------------------------------------------------------------------------
# کمک‌تابع‌ها
# ---------------------------------------------------------------------------

def current_user() -> Optional[User]:
    """کاربر نشست فعلی یا None."""
    username = session.get("username")
    if not username:
        return None
    return User(
        username=username,
        role=session.get("role") or "operator",
        must_change=bool(session.get("must_change")),
    )


def safe_next_url(target: Optional[str]) -> Optional[str]:
    """فقط مسیرهای داخلی برنامه را برای بازگشت می‌پذیرد (جلوگیری از Open Redirect)."""
    if not target:
        return None
    target = target.strip()
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target


def _wants_json() -> bool:
    return request.path.startswith("/api/") or request.is_json


def _client_ip() -> str:
    # برنامه محلی است؛ آدرس واقعی سوکت برای لاگ کافی است (هدرهای قابل جعل استفاده نمی‌شوند).
    return request.remote_addr or ""


def _load_or_create_secret(db) -> str:
    """کلید امضای نشست را یک‌بار می‌سازد و در دیتابیس نگه می‌دارد تا با ری‌استارت باطل نشود."""
    try:
        secret = db.get_config("auth_session_secret")
        if secret:
            return secret
        secret = secrets.token_urlsafe(48)
        db.set_config("auth_session_secret", secret)
        return secret
    except Exception as exc:  # نباید بالا آمدن برنامه را بشکند
        logger.warning("ذخیرهٔ کلید نشست ممکن نشد؛ کلید موقت استفاده می‌شود: %s", exc)
        return secrets.token_urlsafe(48)


def _is_admin_only(path: str, config: LoginConfig) -> bool:
    return any(path == p or path.startswith(p + "/") for p in config.admin_only_paths)


# ---------------------------------------------------------------------------
# ساخت Blueprint
# ---------------------------------------------------------------------------

def create_auth_blueprint(
    *,
    store: UserStore,
    config: LoginConfig,
    throttle: LoginThrottle,
    app_version: str = "",
) -> Blueprint:
    bp = Blueprint("auth", __name__)

    # -- توکن CSRF مخصوص فرم ورود (علاوه بر نگهبان مبدأ در app.py) ----------
    def issue_token() -> str:
        token = session.get("login_csrf")
        if not token:
            token = secrets.token_urlsafe(32)
            session["login_csrf"] = token
        return token

    def token_is_valid(supplied: Optional[str]) -> bool:
        expected = session.get("login_csrf") or ""
        if not expected or not supplied:
            return False
        return hmac.compare_digest(str(supplied), expected)

    def supplied_token() -> str:
        return (
            request.headers.get("X-Login-Token")
            or (request.get_json(silent=True) or {}).get("csrf_token")
            or ""
        )

    # -- احراز هویت ---------------------------------------------------------
    def authenticate(username: str, password: str) -> tuple[Optional[User], str, float]:
        remaining = throttle.lock_remaining(username)
        if remaining > 0:
            return None, "locked", remaining
        user, reason = store.verify_debug(username, password)
        if user is None:
            write_audit(store.db_path, "login_failed", username, f"{reason} ip={_client_ip()}")
            locked_for = throttle.register_failure(username)
            return None, reason, locked_for
        throttle.reset(username)
        write_audit(store.db_path, "login_ok", user.username,
                    f"role={user.role} ip={_client_ip()}")
        return user, "ok", 0.0

    def start_session(user: User) -> str:
        session.clear()
        session.permanent = True
        session["username"] = user.username
        session["role"] = user.role
        session["must_change"] = user.must_change
        session["login_at"] = time.time()
        # توکن جدید بعد از ورود (جلوگیری از Session Fixation و استفادهٔ دوبارهٔ توکن قبلی)
        session["login_csrf"] = secrets.token_urlsafe(32)
        return session["login_csrf"]

    def render_login(step: str = "login", error: str = "", status: int = 200,
                     next_url: Optional[str] = None, username: str = "",
                     require_current: bool = True):
        user = current_user()
        if step != "password" and user and not user.must_change:
            # کاربر وارد شده است؛ صفحهٔ ورود معنا ندارد.
            return redirect(safe_next_url(request.args.get("next")) or "/")
        return (
            render_template(
                "login.html",
                csrf_token=issue_token(),
                app_version=app_version,
                step=step,
                error=error,
                next_url=next_url or "",
                username=username,
                service_name=SERVICE_NAME,
                service_subtitle=SERVICE_SUBTITLE,
                first_run=bool(store.created_default_accounts and config.show_first_run_hint),
                login_enabled=config.enabled,
                min_password_length=config.min_password_length,
                require_current=require_current,
            ),
            status,
        )

    def error_message(reason: str, locked_for: float = 0.0) -> tuple[str, int]:
        if reason == "locked" or locked_for > 0:
            seconds = max(1, int(round(locked_for)))
            return f"{LOCKED_ERROR} ({seconds} ثانیه)", 429
        return GENERIC_LOGIN_ERROR, 401

    def change_password_error(new: str, confirm: str) -> Optional[str]:
        if len(new) < config.min_password_length:
            return f"رمز جدید باید حداقل {config.min_password_length} کاراکتر باشد."
        if len(new) > MAX_PASSWORD_LENGTH:
            return "رمز جدید بیش از حد بلند است."
        if confirm and new != confirm:
            return "تکرار رمز جدید یکسان نیست."
        return None

    def current_password_required() -> bool:
        """در اولین ورود (must_change) با نشست تازه، رمز فعلی لازم نیست."""
        if not session.get("must_change"):
            return True
        try:
            elapsed = time.time() - float(session.get("login_at") or 0)
        except (TypeError, ValueError):
            return True
        return elapsed > config.fresh_login_seconds

    # -- صفحهٔ ورود ---------------------------------------------------------
    @bp.route("/login", methods=["GET"])
    def login_page():
        step = "password" if (session.get("must_change") and session.get("username")) else "login"
        if request.args.get("step") == "password" and session.get("username"):
            step = "password"
        return render_login(
            step=step,
            next_url=safe_next_url(request.args.get("next")) or "",
            require_current=current_password_required(),
        )

    # -- ورود با فرم معمولی (بدون JS) ---------------------------------------
    @bp.route("/login", methods=["POST"])
    def login_form():
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        next_url = safe_next_url(request.form.get("next"))
        if not token_is_valid(request.form.get("csrf_token")):
            return render_login("login", "فرم منقضی شده است؛ صفحه را دوباره باز کنید.", 403,
                                next_url, username)
        user, reason, locked_for = authenticate(username, password)
        if user is None:
            message, status = error_message(reason, locked_for)
            return render_login("login", message, status, next_url, username)
        start_session(user)
        if user.must_change:
            return redirect("/login?step=password")
        return redirect(next_url or "/")

    # -- ورود با API (صفحهٔ ورود جاوااسکریپتی) -------------------------------
    @bp.route("/api/auth/login", methods=["POST"])
    def login_api():
        payload = request.get_json(silent=True) or {}
        if not token_is_valid(supplied_token()):
            return jsonify({"error": "نشست فرم منقضی شده است. صفحه را دوباره باز کنید.",
                            "reload": True}), 403
        username = (payload.get("username") or "").strip()
        password = payload.get("password") or ""
        if len(username) > MAX_USERNAME_LENGTH:
            return jsonify({"error": "نام کاربری نامعتبر است."}), 400
        user, reason, locked_for = authenticate(username, password)
        if user is None:
            message, status = error_message(reason, locked_for)
            body = {"error": message}
            if status == 429:
                body["retry_after"] = int(round(locked_for))
                return jsonify(body), status, {"Retry-After": str(body["retry_after"])}
            return jsonify(body), status
        token = start_session(user)
        redirect_to = "/login?step=password" if user.must_change else (
            safe_next_url(payload.get("next")) or "/"
        )
        return jsonify({
            "status": "ok",
            "username": user.username,
            "role": user.role,
            "must_change": user.must_change,
            "csrf_token": token,
            "redirect": redirect_to,
        })

    # -- خروج ---------------------------------------------------------------
    @bp.route("/api/auth/logout", methods=["POST"])
    def logout_api():
        username = session.get("username") or ""
        if username:
            write_audit(store.db_path, "logout", username)
        session.clear()
        return jsonify({"status": "ok", "redirect": "/login"})

    @bp.route("/logout", methods=["POST", "GET"])
    def logout_form():
        # نگهبان مبدأ در app.py جلوی درخواست‌های بین‌سایتی را می‌گیرد.
        username = session.get("username") or ""
        if username:
            write_audit(store.db_path, "logout", username)
        session.clear()
        if _wants_json():
            return jsonify({"status": "ok", "redirect": "/login"})
        return redirect("/login")

    # -- وضعیت نشست ---------------------------------------------------------
    @bp.route("/api/auth/me", methods=["GET"])
    def me():
        user = current_user()
        return jsonify({
            "authenticated": bool(user),
            "login_enabled": config.enabled,
            "username": user.username if user else None,
            "role": user.role if user else None,
            "must_change": bool(user.must_change) if user else False,
            "csrf_token": issue_token() if user else None,
            "app_version": app_version,
        })

    # -- تغییر رمز ----------------------------------------------------------
    @bp.route("/api/auth/change_password", methods=["POST"])
    def change_password():
        user = current_user()
        if not user:
            return jsonify({"error": SESSION_EXPIRED_ERROR, "auth_required": True}), 401
        payload = request.get_json(silent=True) or {}
        if not token_is_valid(supplied_token()):
            return jsonify({"error": "توکن امنیتی نامعتبر است؛ صفحه را دوباره باز کنید.",
                            "reload": True}), 403

        new_password = payload.get("new_password") or ""
        confirm = payload.get("confirm_password") or ""
        supplied_current = payload.get("current_password") or ""

        problem = change_password_error(new_password, confirm)
        if problem:
            return jsonify({"error": problem}), 400

        if supplied_current:
            verified, _reason = store.verify_debug(user.username, supplied_current)
            if verified is None:
                write_audit(store.db_path, "password_change_denied", user.username, "wrong_current")
                return jsonify({"error": "رمز فعلی درست نیست."}), 403
            if supplied_current == new_password:
                return jsonify({"error": "رمز جدید باید با رمز فعلی متفاوت باشد."}), 400
        elif current_password_required():
            return jsonify({"error": "رمز فعلی را وارد کنید."}), 400
        # در غیر این صورت: تغییر اجباریِ درست بعد از ورود؛ همان لحظه هویت تأیید شده است.

        if not store.set_password(user.username, new_password, must_change=False):
            return jsonify({"error": "تغییر رمز انجام نشد؛ دوباره تلاش کنید."}), 500

        session["must_change"] = False
        return jsonify({
            "status": "ok",
            "message": "رمز عبور با موفقیت تغییر کرد.",
            "redirect": "/",
        })

    # -- فهرست کاربران (فقط admin) ------------------------------------------
    @bp.route("/api/auth/users", methods=["GET"])
    def list_users():
        user = current_user()
        if not user:
            return jsonify({"error": SESSION_EXPIRED_ERROR, "auth_required": True}), 401
        if not user.is_admin:
            return jsonify({"error": "این بخش فقط برای مدیر (admin) مجاز است.",
                            "admin_only": True}), 403
        return jsonify({"users": store.list_users()})

    return bp


# ---------------------------------------------------------------------------
# نگهبان دسترسی + نصب روی اپ
# ---------------------------------------------------------------------------

def build_guard(config: LoginConfig, *, app_version: str = "") -> Callable:
    """تابع before_request: ورود اجباری + محدودیت نقش + اجبار تغییر رمز."""

    def guard():
        if not config.enabled:
            return None
        path = request.path
        if path.startswith("/static/") or path in config.public_paths:
            return None

        user = current_user()
        if user is None:
            if _wants_json():
                return jsonify({"error": SESSION_EXPIRED_ERROR, "auth_required": True}), 401
            next_url = request.full_path.rstrip("?") if request.query_string else path
            return redirect("/login?" + urlencode({"next": next_url}))

        if user.must_change and path not in config.must_change_allowed_paths:
            if _wants_json():
                return jsonify({"error": "ابتدا رمز عبور خود را تغییر دهید.",
                                "must_change_password": True}), 403
            return redirect("/login?step=password")

        if not user.is_admin and _is_admin_only(path, config):
            if _wants_json():
                return jsonify({"error": "این بخش فقط برای مدیر (admin) مجاز است.",
                                "admin_only": True}), 403
            return redirect("/")

        return None

    return guard


@dataclass
class LoginModule:
    """دستگیرهٔ ماژول نصب‌شده (برای تست و دسترسی برنامه به انبار کاربران)."""

    config: LoginConfig
    store: UserStore
    throttle: LoginThrottle
    blueprint: Blueprint


def install_login(
    app,
    db,
    *,
    enabled: Optional[bool] = None,
    config: Optional[LoginConfig] = None,
    app_version: str = "",
) -> LoginModule:
    """ماژول ورود را روی اپ Flask نصب می‌کند و دستگیرهٔ آن را برمی‌گرداند."""
    cfg = config or load_config(enabled=enabled)
    store = UserStore(db.db_path)
    throttle = LoginThrottle(cfg.max_failed_attempts, cfg.lockout_seconds)

    if not app.secret_key:
        app.secret_key = _load_or_create_secret(db)

    app.config["SESSION_COOKIE_NAME"] = cfg.session_cookie_name
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=cfg.session_lifetime_seconds)

    blueprint = create_auth_blueprint(
        store=store, config=cfg, throttle=throttle, app_version=app_version,
    )
    app.register_blueprint(blueprint)
    app.before_request(build_guard(cfg, app_version=app_version))

    @app.context_processor
    def inject_auth_context():  # pragma: no cover - قالب‌ها در تست‌های وب سنجیده می‌شوند
        return {"auth_user": current_user(), "login_enabled": cfg.enabled}

    logger.info("ماژول ورود نصب شد (enabled=%s، مسیر دیتابیس=%s)", cfg.enabled, store.db_path)
    return LoginModule(config=cfg, store=store, throttle=throttle, blueprint=blueprint)


def login_required(view):
    """دکوراتور برای APIهای آینده که باید فقط با نشست معتبر اجرا شوند."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return jsonify({"error": SESSION_EXPIRED_ERROR, "auth_required": True}), 401
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    """دکوراتور برای APIهای آینده که فقط نقش admin اجازه دارد."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify({"error": SESSION_EXPIRED_ERROR, "auth_required": True}), 401
        if not user.is_admin:
            return jsonify({"error": "این بخش فقط برای مدیر (admin) مجاز است.",
                            "admin_only": True}), 403
        return view(*args, **kwargs)

    return wrapper
