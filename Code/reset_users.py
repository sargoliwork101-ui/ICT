# -------------------------------------------------------------------
# Project: ICT Analyzer Pro
# Module: reset_users — بازیابی دسترسی وقتی رمز ادمین فراموش شده است
# Version: 27.23
# -------------------------------------------------------------------
"""بازنشانی کاربران با پشتیبان‌گیری خودکار (کاملاً آفلاین).

کاربرد: اگر رمز admin را فراموش کردید، این اسکریپت را یک‌بار اجرا کنید تا
حساب‌ها به حالت اولیه برگردند (admin/admin و operator/operator). گزارش‌ها،
تنظیمات و بقیهٔ داده‌ها دست‌نخورده می‌مانند؛ فقط جدول ``users`` بازنشانی می‌شود.

اجرا:
    python Code/reset_users.py            # با تأیید تعاملی
    python Code/reset_users.py --yes      # بدون پرسش (برای اسکریپت)
    python Code/reset_users.py --db "D:/path/ict_data.db"
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from auth_store import UserStore  # noqa: E402


def default_db_path() -> Path:
    app_data = Path(os.environ.get("APPDATA", Path.home())) / "ICTAnalyzerPro"
    return app_data / "ict_data.db"


def backup_database(db_path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = db_path.with_name(f"{db_path.name}.bak-reset-{stamp}")
    shutil.copy2(db_path, backup)
    return backup


def self_check(db_path: Path) -> bool:
    """بررسی اینکه ورود با admin/admin بعد از بازنشانی درست کار می‌کند."""
    user = UserStore(db_path).verify("admin", "admin")
    return user is not None and user.is_admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="بازنشانی کاربران ICT Analyzer Pro")
    parser.add_argument("--db", help="مسیر دیتابیس (پیش‌فرض: %%APPDATA%%/ICTAnalyzerPro/ict_data.db)")
    parser.add_argument("--yes", action="store_true", help="بدون پرسش تأیید اجرا شود")
    args = parser.parse_args(argv)

    db_path = Path(args.db).expanduser() if args.db else default_db_path()
    print(f"دیتابیس: {db_path}")

    if not db_path.is_file():
        print("❌ فایل دیتابیس پیدا نشد. اگر برنامه هنوز یک‌بار اجرا نشده، ابتدا آن را اجرا کنید.")
        return 2

    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute("PRAGMA quick_check").fetchone()
    except sqlite3.DatabaseError as exc:
        print(f"❌ دیتابیس قابل خواندن نیست ({exc}). از نسخهٔ پشتیبان استفاده کنید.")
        return 3

    if not args.yes:
        answer = input("همهٔ رمزها به حالت اولیه برگردند؟ (پشتیبان خودکار گرفته می‌شود) [y/N]: ")
        if answer.strip().lower() not in ("y", "yes", "بله"):
            print("لغو شد.")
            return 1

    try:
        backup = backup_database(db_path)
        print(f"✅ پشتیبان: {backup}")
        count = UserStore(db_path).reset_default_users()
        print(f"✅ {count} حساب پیش‌فرض ساخته شد: admin/admin و operator/operator")
        if self_check(db_path):
            print("✅ خودبررسی: ورود admin/admin درست کار می‌کند.")
        else:
            print("⚠️ خودبررسی ناموفق بود؛ لطفاً فایل auth_debug.log کنار دیتابیس را بررسی کنید.")
            return 4
    except OSError as exc:
        print(f"❌ خطا در نوشتن: {exc}")
        return 5

    print("حالا برنامه را اجرا کنید و با admin / admin وارد شوید و رمز را عوض کنید.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
