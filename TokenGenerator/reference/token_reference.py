# -*- coding: utf-8 -*-
"""مرجعِ دقیقِ الگوریتم کد ۴ رقمیِ ادمین — ICT Token.

این فایل «قرارداد» است: هر پیاده‌سازی دیگری (اپ گوشی به Kotlin، و بعداً سمت
کامپیوتر) باید بیت‌به‌بیت همین جواب را بدهد. بردارهای تستِ Kotlin از همین
اسکریپت ساخته شده‌اند.

اجرا:
    python reference/token_reference.py "کلید من"
    python reference/token_reference.py "کلید من" 1766400000

الگوریتم (ساده و ثابت):
    ۱. کلیدِ متنی (همان متنِ فایلِ کلید) → بایت‌های UTF-8، پس از حذفِ فاصله‌های
       دو سر و خطِ جدید (strip).
    ۲. پنجرهٔ زمانی = ثانیهٔ یونیکس // ۶۰ (هر کد ۶۰ ثانیه زنده است).
    ۳. mac = HMAC-SHA256(کلید, رشتهٔ اعشاریِ شمارهٔ پنجره)
    ۴. کد = (عددِ بزرگِ mac mod 10000) با صفرِ پیشوند تا ۴ رقم.

دو نوع کد با همین کلید ساخته می‌شود و **هرگز با هم قاطی نمی‌شوند**:

- ``code_at`` (کدِ زمانی): پیام = شمارهٔ پنجره (``"29440000"``).
- ``response_for_challenge`` (کدِ ورودِ ادمین): پیام = ``"ADMIN|1234"`` که
  ۱۲۳۴ همان چالشِ ۴ رقمیِ برنامهٔ پرینتر است. جریان: پرینتر چالش می‌دهد →
  گوشی پاسخ می‌دهد → پاسخ در پرینتر زده می‌شود.
"""
from __future__ import annotations

import hashlib
import hmac
import sys
import time

WINDOW_SECONDS = 60


def key_bytes(key_text: str) -> bytes:
    return key_text.strip().encode("utf-8")


def window_of(unix_seconds: int) -> int:
    return unix_seconds // WINDOW_SECONDS


def code_for_window(key: bytes, window: int) -> str:
    mac = hmac.new(key, str(window).encode("ascii"), hashlib.sha256).digest()
    return str(int.from_bytes(mac, "big") % 10000).zfill(4)


def code_at(key_text: str, unix_seconds: int) -> str:
    return code_for_window(key_bytes(key_text), window_of(unix_seconds))


def seconds_left(unix_seconds: int) -> int:
    return WINDOW_SECONDS - (unix_seconds % WINDOW_SECONDS)


CHALLENGE_PREFIX = "ADMIN|"


def is_challenge(text: str) -> bool:
    """آیا ورودی همان چالشِ ۴ رقمی است؟"""
    trimmed = text.strip()
    return len(trimmed) == 4 and trimmed.isdigit()


def response_for_challenge(key_text: str, challenge: str) -> str:
    """پاسخِ ۴ رقمی برای چالشِ ۴ رقمیِ برنامهٔ پرینتر (همان چیزی که اپ گوشی می‌دهد)."""
    if not is_challenge(challenge):
        raise ValueError("چالش باید دقیقاً ۴ رقم باشد")
    mac = hmac.new(
        key_bytes(key_text),
        (CHALLENGE_PREFIX + challenge.strip()).encode("ascii"),
        hashlib.sha256,
    ).digest()
    return str(int.from_bytes(mac, "big") % 10000).zfill(4)


def key_file_bytes(path: str) -> bytes:
    """کلیدِ روی کامپیوتر: متنِ فایل؛ خطِ جدیدِ آخر و فاصله‌های دو سر حذف می‌شوند."""
    with open(path, "rb") as fh:
        raw = fh.read()
    return raw.decode("utf-8-sig").strip().encode("utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    key_text = argv[1]
    now = int(argv[2]) if len(argv) > 2 else int(time.time())
    print(f"پنجره: {window_of(now)}")
    print(f"کدِ زمانی: {code_at(key_text, now)}")
    print(f"اعتبار:    {seconds_left(now)} ثانیه")
    if len(argv) > 3:
        challenge = argv[3]
        print(f"چالش:      {challenge}")
        print(f"کدِ ورود:  {response_for_challenge(key_text, challenge)}")
    else:
        print("برای کدِ ورودِ ادمین: python token_reference.py \"کلید\" <ثانیه> <چالش ۴ رقمی>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
