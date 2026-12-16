# -------------------------------------------------------------------
# Project: ICT Printer
# Module: بازیابی دسترسی — بازنشانی حساب‌ها به حالت اولیه (admin/admin، operator/operator)
# Version: 1.48.0
# -------------------------------------------------------------------

import os
import sys
import shutil
import sqlite3
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import auth
import db as db_gate
import recovery_token


def main():
    token_path = recovery_token.default_token_path()
    recovery_token.ensure_token(token_path)
    entered = input("توکن بازیابی (از فایل admin_recovery.token) را وارد کنید: ").strip()
    if not recovery_token.verify_token(entered, token_path):
        print("[خطا] توکن نامعتبر است. عملیات بازنشانی لغو شد.")
        return 1

    db = config.DB_PATH
    print(f"مسیر دیتابیس این برنامه: {db}")

    # ۱.۶۶.۵۵ (حالت سرور): بدون فایل محلی — بازنشانی مستقیم روی سرور
    if db_gate.is_server_path(config.DB_PATH):
        print("حالت سرور انتخاب شده است؛ بازنشانی حساب‌ها روی سرور انجام می‌شود.")
        try:
            auth.UserStore(config.DB_PATH).reset_default_users()
            check = auth.UserStore(config.DB_PATH)
            ok = (check.verify("admin", "admin") == "admin"
                  and check.verify("operator", "operator") == "operator")
            if ok:
                recovery_token.rotate_token(token_path)
            print("حساب‌ها بازنشانی شدند: admin / admin  —  operator / operator")
            print("✅ خودبررسی تأیید شد." if ok else "❌ خودبررسی شکست خورد.")
            return 0 if ok else 4
        except Exception as exc:
            print(f"بازنشانی انجام نشد: {exc}")
            return 3

    if not os.path.exists(db):
        print("دیتابیس هنوز ساخته نشده است؛ با اجرای خود برنامه، حساب‌های پیش‌فرض ساخته می‌شوند.")
        return 0

    # تشخیص دیتابیس خراب
    try:
        conn = sqlite3.connect(db)
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        conn.close()
        if integrity.lower() != "ok":
            raise sqlite3.DatabaseError(f"integrity_check: {integrity}")
    except Exception as exc:
        print(f"\nدیتابیس ظاهراً خراب است ({exc}).")
        print("راه‌حل: این فایل را تغییر نام دهید تا برنامه از نو بسازدش:")
        print(f'  rename "{db}" "ict_printer.db.broken"')
        print("(تاریخچهٔ چاپ در فایل پشتیبان و همین فایل باقی می‌ماند.)")
        return 2

    backup = f"{db}.bak-{datetime.now():%Y%m%d-%H%M%S}"
    shutil.copy2(db, backup)
    print(f"پشتیبان ساخته شد: {backup}")

    try:
        users = auth.UserStore(db)
        users.reset_default_users()
    except Exception as exc:
        print(f"بازنشانی انجام نشد: {exc}")
        print(f"پشتیبان دست‌نخورده باقی ماند: {backup}")
        return 3

    # خودبررسی: ورود با admin/admin باید کار کند
    check = auth.UserStore(db)
    ok = check.verify("admin", "admin") == "admin" and check.verify("operator", "operator") == "operator"
    print("حساب‌ها بازنشانی شدند: admin / admin  —  operator / operator")
    print(f"تعداد حساب‌ها بعد از بازنشانی: {len(check.list_users())}")
    if ok:
        recovery_token.rotate_token(token_path)
        print("✅ خودبررسی: ورود با admin/admin و operator/operator تأیید شد.")
    else:
        print("❌ خودبررسی شکست خورد — این فایل reset_users را با همین پوشهٔ Code اجرا کنید.")
        return 4
    print("بعد از ورود، از دکمهٔ «تغییر رمز» رمزها را عوض کنید.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
