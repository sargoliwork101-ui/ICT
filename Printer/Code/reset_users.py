# -------------------------------------------------------------------
# Project: ICT Printer
# Module: بازیابی دسترسی — بازنشانی حساب‌ها به حالت اولیه (admin/admin، operator/operator)
# Version: 1.31.14
# -------------------------------------------------------------------

import os
import sys
import shutil
import sqlite3
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import auth


def main():
    db = config.DB_PATH
    print(f"مسیر دیتابیس این برنامه: {db}")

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
        print("راه‌حل: این فایل را تغییر نام دهید تا برنامه از نو بسازیدش:")
        print(f'  rename "{db}" "ict_printer.db.bozorad"')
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
        print("✅ خودبررسی: ورود با admin/admin و operator/operator تأیید شد.")
    else:
        print("❌ خودبررسی شکست خورد — این فایل reset_users را با همین پوشهٔ Code اجرا کنید.")
        return 4
    print("بعد از ورود، از دکمهٔ «تغییر رمز» رمزها را عوض کنید.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
