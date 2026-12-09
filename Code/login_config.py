# -------------------------------------------------------------------
# Project: ICT Analyzer Pro
# Module: login_config — تنظیمات ماژول ورود (بدون وابستگی به Flask)
# Version: 27.23
# -------------------------------------------------------------------
"""تنظیمات ماژول ورود در یک نقطه (قانون ۱۰: منبع واحد).

``enabled`` به‌صورت پیش‌فرض روشن نیست تا افزودن این ماژول رفتار فعلی برنامه
را تغییر ندهد و با کار همزمان روی بقیهٔ کد تداخل نکند. برای فعال‌کردن
اجبار ورود، یا متغیر محیطی ``ICT_LOGIN_ENABLED=1`` را ست کنید یا
``DEFAULT_ENABLED`` را True کنید.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace

DEFAULT_ENABLED = False
ENV_FLAG = "ICT_LOGIN_ENABLED"

# مسیرهایی که فقط نقش admin اجازهٔ دسترسی دارد.
# بر اساس «مسیر» نوشته شده‌اند (نه نام تابع) تا با تغییر نام routeها هم پایدار بمانند.
ADMIN_ONLY_PATHS: tuple[str, ...] = (
    "/api/delete_db",
    "/api/choose_folder_dialog",
    "/api/open_file",
    "/api/auth/users",
)

# مسیرهایی که بدون ورود هم در دسترس‌اند.
PUBLIC_PATHS: tuple[str, ...] = (
    "/login",
    "/logout",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/me",
    "/api/heartbeat",
    "/favicon.ico",
)

# مسیرهایی که در حالت «باید رمز عوض شود» هم مجازند.
MUST_CHANGE_ALLOWED_PATHS: tuple[str, ...] = (
    "/login",
    "/logout",
    "/api/auth/logout",
    "/api/auth/me",
    "/api/auth/change_password",
    "/api/heartbeat",
)


def _env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class LoginConfig:
    enabled: bool = DEFAULT_ENABLED
    session_lifetime_seconds: int = 12 * 3600
    max_failed_attempts: int = 5
    lockout_seconds: int = 60
    min_password_length: int = 8
    session_cookie_name: str = "ict_session"
    show_first_run_hint: bool = True
    # پنجرهٔ زمانی «ورود تازه» که در آن تغییر رمز اجباری بدون رمز فعلی مجاز است.
    fresh_login_seconds: int = 300
    admin_only_paths: tuple[str, ...] = field(default=ADMIN_ONLY_PATHS)
    public_paths: tuple[str, ...] = field(default=PUBLIC_PATHS)
    must_change_allowed_paths: tuple[str, ...] = field(default=MUST_CHANGE_ALLOWED_PATHS)


def load_config(enabled: bool | None = None) -> LoginConfig:
    """پیکربندی را می‌سازد؛ ``enabled`` صریح بر متغیر محیطی اولویت دارد."""
    config = LoginConfig(enabled=_env_flag(ENV_FLAG, DEFAULT_ENABLED))
    if enabled is not None:
        config = replace(config, enabled=bool(enabled))
    return config


def with_overrides(config: LoginConfig, **overrides) -> LoginConfig:
    """کپی تغییر‌یافته از تنظیمات (برای تست‌ها و پیکربندی‌های خاص)."""
    return replace(config, **overrides)
