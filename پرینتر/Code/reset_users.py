# -------------------------------------------------------------------
# Project: ICT Printer
# Module: بازیابی دسترسی — بازنشانی حساب‌ها به حالت اولیه (admin/admin، operator/operator)
# Version: 1.2.1
# -------------------------------------------------------------------

import os
import sys
import shutil
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import auth


def main():
    db = config.DB_PATH
    if not os.path.exists(db):
        print("دیتابیس هنوز ساخته نشده است؛ با اجرای خود برنامه، حساب‌های پیش‌فرض ساخته می‌شوند.")
        return 0
    backup = f"{db}.bak-{datetime.now():%Y%m%d-%H%M%S}"
    shutil.copy2(db, backup)
    users = auth.UserStore(db)
    users.reset_default_users()
    print("حساب‌ها به حالت اولیه بازنشانی شدند:")
    print("  admin    / admin")
    print("  operator / operator")
    print(f"پشتیبان دیتابیس قبل از بازنشانی: {backup}")
    print("توصیه: بعد از ورود، از دکمهٔ «تغییر رمز» رمزها را عوض کنید.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
