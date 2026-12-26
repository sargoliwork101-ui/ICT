# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل «ورود ادمین با کد ۴ رقمیِ گوشی» — بدون tkinter و webview
# Version: 1.66.134
# -------------------------------------------------------------------
"""ورودِ دومرحله‌ایِ ادمین با اپ آفلاین گوشی (`TokenGenerator/`).

جریان (قرار صاحب پروژه):

    پرینتر: چالشِ ۴ رقمی نشان می‌دهد  →  ۴۸۰۲   (۶۰ ثانیه، یکبارمصرف)
    گوشی:   کد ۴۸۰۲ را می‌زنی        →  پاسخ: ۱۸۵۲
    پرینتر: پاسخ ۱۸۵۲ را می‌زنی      →  ورود ادمین

قراردادها:

۱) **پیش‌فرض خاموش است** (`admin_token_mode = "off"`). تا وقتی صاحب پروژه در
   «تنظیمات» روشنش نکند، رفتار برنامه **عیناً همان قبلی** است: فقط رمز ادمین.
   یعنی هیچ نصبی به‌خاطر این قابلیت از کار نمی‌افتد.
۲) سه حالت: `off` (فقط رمز) · `both` (رمز یا کد — پیشنهادشده) · `only`
   (فقط کد؛ رمز بسته می‌شود — برای وقتی که صاحب پروژه رمز را حذف می‌کند).
۳) کلید از فایل متنی `admin_key.txt` خوانده می‌شود: اول کنار exe/برنامه، بعد
   `%APPDATA%\\ICTPrinter`. متنِ همان فایل باید با کلید اپ گوشی یکی باشد.
۴) کد فقط **۶۰ ثانیه** معتبر است؛ هر چالش یکبارمصرف است؛ بعد از **۳ خطا**
   ورود با کد برای **۶۰ ثانیه** قفل می‌شود (شمارنده در دیتابیس می‌ماند تا با
   بستنِ پنجره صفر نشود).
۵) الگوریتم همان `TokenGenerator/reference/token_reference.py` است:
   `پاسخ = HMAC-SHA256(key, "ADMIN|چالش") mod 10000` با صفرِ پیشوند.
"""
import hashlib
import hmac
import os
import secrets
import sys
import time

import config

# ---- تنظیمات ---------------------------------------------------------------
MODE_KEY = "admin_token_mode"
MODE_OFF = "off"          # فقط رمز ادمین (رفتار قبلی — پیش‌فرض)
MODE_BOTH = "both"        # رمز یا کد (هر دو)
MODE_ONLY = "only"        # فقط کد
MODES = (MODE_OFF, MODE_BOTH, MODE_ONLY)
MODE_LABELS = {
    MODE_OFF: "خاموش — فقط رمز ادمین (پیش‌فرض)",
    MODE_BOTH: "هر دو روش — رمز ادمین یا کد گوشی",
    MODE_ONLY: "فقط کد گوشی — رمز ادمین بسته",
}

KEY_FILE_NAME = "admin_key.txt"
CHALLENGE_PREFIX = "ADMIN|"
CHALLENGE_SECONDS = 60
MAX_FAILS = 3
LOCK_SECONDS = 60

FAILS_KEY = "admin_token_fails"
LOCK_KEY = "admin_token_lock_until"


# ---- حالت ------------------------------------------------------------------
def normalize_mode(value):
    """هر ورودی نامعتبر → `off` (هیچ‌وقت برنامه را قفل نمی‌کند)."""
    text = str(value or "").strip().lower()
    return text if text in MODES else MODE_OFF


def mode(history):
    return normalize_mode(history.get_kv(MODE_KEY, MODE_OFF))


def set_mode(history, value):
    chosen = normalize_mode(value)
    history.set_kv(MODE_KEY, chosen)
    return chosen


def is_enabled(history):
    return mode(history) in (MODE_BOTH, MODE_ONLY)


def is_token_only(history):
    """«فقط کد گوشی» واقعاً وقتی اعمال می‌شود که کلید هم در دسترس باشد (۱.۶۶.۱۳۶).

    اگر کلید پاک شود (یا هیچ‌وقت گذاشته نشود)، رمز ادمین **دوباره کار می‌کند** تا
    برنامه هیچ‌وقت قفل نشود؛ مقدارِ ذخیره‌شده در تنظیمات دست نمی‌خورد.
    """
    return mode(history) == MODE_ONLY and has_key()


# ---- کلید ------------------------------------------------------------------
def _base_dirs():
    """جاهایی که `admin_key.txt` می‌تواند باشد، به ترتیب اولویت."""
    places = [getattr(config, "APP_DATA_DIR", "") or ""]
    if getattr(sys, "frozen", False):
        places.append(os.path.dirname(os.path.abspath(sys.executable)))
    places.append(getattr(config, "BUNDLE_DIR", "") or "")
    places.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    result = []
    for place in places:
        if place and place not in result:
            result.append(place)
    return result


def key_candidates():
    return [os.path.join(place, KEY_FILE_NAME) for place in _base_dirs()]


def key_path():
    """مسیر فایلی که واقعاً کلید دارد، وگرنه `None`."""
    for path in key_candidates():
        try:
            if os.path.isfile(path) and read_key(path):
                return path
        except Exception:
            continue
    return None


def read_key(path=None):
    """متنِ کلید (خطِ جدیدِ آخر و فاصله‌های دو سر حذف می‌شوند) یا رشتهٔ خالی."""
    path = path or key_path()
    if not path:
        return ""
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().strip()
    except Exception:
        return ""


def has_key():
    return bool(read_key())


def key_hint():
    """جملهٔ فارسیِ وضعیتِ کلید — برای «تنظیمات» و صفحهٔ ورود."""
    path = key_path()
    if path:
        return f"کلید پیدا شد: {path}"
    expected = key_candidates()[0]
    return (f"فایل {KEY_FILE_NAME} پیدا نشد — متنِ کلیدِ گوشی را در این فایل بگذارید: "
            f"{expected}")


# ---- کد --------------------------------------------------------------------
_ASCII = {ord(fa): ord(en) for fa, en in zip("۰۱۲۳۴۵۶۷۸۹", "0123456789")}
_ASCII.update({ord(fa): ord(en) for fa, en in zip("٠١٢٣٤٥٦٧٨٩", "0123456789")})


def ascii_digits(text):
    """رقم‌های فارسی/عربی → لاتین (کاربر ممکن است با کیبورد فارسی بنویسد)."""
    return str(text or "").strip().translate(_ASCII)


def is_challenge(text):
    value = ascii_digits(text)
    return len(value) == 4 and value.isdigit()


def is_response(text):
    return is_challenge(text)


def digits4(mac):
    """۳۲ بایت هش → ۴ رقم با صفرِ پیشوند (همان الگوریتم اپ گوشی)."""
    acc = 0
    for byte in mac:
        acc = (acc * 256 + byte) % 10000
    return str(acc).zfill(4)


def response_for_challenge(key_text, challenge):
    """پاسخِ ۴ رقمی برای چالش (همان چیزی که اپ گوشی نشان می‌دهد)."""
    mac = hmac.new(
        str(key_text or "").strip().encode("utf-8"),
        (CHALLENGE_PREFIX + ascii_digits(challenge)).encode("ascii"),
        hashlib.sha256,
    ).digest()
    return digits4(mac)


def verify_response(key_text, challenge, response):
    """مقایسهٔ ثابت‌مدت؛ در صورت نبودِ کلید/ورودیِ نامعتبر → `False`."""
    if not key_text or not is_challenge(challenge) or not is_response(response):
        return False
    expected = response_for_challenge(key_text, challenge)
    return hmac.compare_digest(expected, ascii_digits(response))


def new_challenge():
    """چالشِ تصادفیِ ۴ رقمی (ممکن است با صفر شروع شود)."""
    return str(secrets.randbelow(10000)).zfill(4)


# ---- قفلِ تلاش‌های ناموفق ---------------------------------------------------
def _number(history, key, default=0):
    try:
        return int(str(history.get_kv(key, str(default))).strip() or default)
    except (TypeError, ValueError):
        return default


def fails(history):
    return max(0, _number(history, FAILS_KEY, 0))


def lock_until(history):
    return _number(history, LOCK_KEY, 0)


def lock_remaining(history, now=None):
    """چند ثانیه قفل مانده (۰ = باز)."""
    now = int(now if now is not None else time.time())
    return max(0, lock_until(history) - now)


def is_locked(history, now=None):
    return lock_remaining(history, now) > 0


def register_failure(history, now=None):
    """یک خطا ثبت می‌کند؛ خروجی: (تعداد خطاها, ثانیهٔ قفلِ‌مانده)."""
    now = int(now if now is not None else time.time())
    count = fails(history) + 1
    history.set_kv(FAILS_KEY, count)
    if count >= MAX_FAILS:
        history.set_kv(LOCK_KEY, now + LOCK_SECONDS)
        history.set_kv(FAILS_KEY, 0)
        return count, LOCK_SECONDS
    return count, lock_remaining(history, now)


def reset_failures(history):
    """بعد از ورودِ موفق: شمارنده و قفل پاک می‌شوند."""
    history.set_kv(FAILS_KEY, 0)
    history.set_kv(LOCK_KEY, 0)


# ---- وضعیت برای رابط --------------------------------------------------------
def state(history):
    return {
        "mode": mode(history),
        "modes": [{"value": value, "label": MODE_LABELS[value]} for value in MODES],
        "enabled": is_enabled(history),
        "token_only": is_token_only(history),
        "key_found": has_key(),
        "key_file": KEY_FILE_NAME,
        "key_hint": key_hint(),
        "challenge_seconds": CHALLENGE_SECONDS,
        "max_fails": MAX_FAILS,
        "lock_seconds": LOCK_SECONDS,
        "locked_for": lock_remaining(history),
    }
