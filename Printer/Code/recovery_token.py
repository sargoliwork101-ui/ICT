# -------------------------------------------------------------------
# Project: ICT Printer
# Module: توکن امن بازیابی رمز ادمین (فقط برای مدیر سیستم، کنار برنامه)
# Version: 1.50.0
# -------------------------------------------------------------------
"""تولید، بررسی و چرخش توکن بازیابی رمز ادمین.

کاربران عادی نباید از روی صفحهٔ ورود بتوانند رمز ادمین را بازنشانی کنند.
فقط ادمین که به فایل `admin_recovery.token` کنار برنامه دسترسی دارد، می‌تواند
با وارد کردن این توکن رمز حساب `admin` را بازنشانی کند.
"""

import os
import secrets
import sys

import config

TOKEN_FILENAME = "admin_recovery.token"


def default_token_path():
    """مسیر پیش‌فرض فایل توکن کنار برنامه (پوشهٔ Printer یا کنار exe)."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else config.BUNDLE_DIR
    return os.path.join(base, TOKEN_FILENAME)


def ensure_token(token_path=None):
    """اگر فایل توکن وجود نداشته باشد، یک توکن تصادفی امن می‌سازد و برمی‌گرداند."""
    path = token_path or default_token_path()
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            existing = fh.read().strip()
        if existing:
            return existing
    return rotate_token(path)


def rotate_token(token_path=None):
    """تولید توکن جدید و ذخیره در فایل (پس از هر بار بازیابی موفق صدا زده می‌شود)."""
    path = token_path or default_token_path()
    token = "ICT-" + secrets.token_urlsafe(18)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


def verify_token(candidate, token_path=None):
    """بررسی امن توکن واردشده با مقایسهٔ زمان‌ثابت (constant-time)."""
    if not candidate or not isinstance(candidate, str):
        return False
    path = token_path or default_token_path()
    if not os.path.isfile(path):
        return False
    with open(path, "r", encoding="utf-8") as fh:
        expected = fh.read().strip()
    if not expected:
        return False
    return secrets.compare_digest(candidate.strip(), expected)


if __name__ == "__main__":
    import auth
    import backup

    path = default_token_path()
    ensure_token(path)
    print("=== بازیابی رمز ادمین ICT Printer ===")
    entered = input("توکن بازیابی (از فایل admin_recovery.token) را وارد کنید: ").strip()
    if not verify_token(entered, path):
        print("[خطا] توکن نامعتبر است. عملیات لغو شد.")
        sys.exit(1)
    try:
        from datetime import datetime
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dest = os.path.join(os.path.dirname(os.path.abspath(config.DB_PATH)),
                                   f"ict_printer.before-recovery-{stamp}.db")
        backup.create(config.DB_PATH, backup_dest)
    except Exception as exc:
        print(f"[هشدار] ساخت پشتیبان ناموفق بود: {exc}")  # CLI — خطا نباید بی‌صدا بلعیده شود
    store = auth.UserStore(config.DB_PATH)
    store.reset_default_users()
    rotate_token(path)
    print("انجام شد — حساب admin به حالت اولیه (admin/admin) بازنشانی شد؛ بلافاصله رمز را عوض کنید.")
    print(f"توکن جدید تولید و در فایل {path} ذخیره شد.")
