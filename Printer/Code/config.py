# -------------------------------------------------------------------
# Project: ICT Printer — چاپ خودکار نتیجهٔ تست ICT روی پرینترهای ویندوز
# Module: تنظیمات سراسری و مسیرهای برنامه
# Version: 1.28.3
# -------------------------------------------------------------------

import os

APP_NAME = "ICT Printer"
APP_VERSION = "1.28.3"

# پوشهٔ دادهٔ کاربر (ویندوز: %APPDATA%\ICTPrinter) — دیتابیس تاریخچه و تنظیمات
APP_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ICTPrinter")
DB_PATH = os.path.join(APP_DATA_DIR, "ict_printer.db")

DEFAULT_PASS_TEMPLATE = "QC PASSED\nDate: {date}\nTime: {time}"
DEFAULT_FAIL_TEMPLATE = "QC FAILED\nDate: {date}\nTime: {time}"

# صفحهٔ ورود/کاربران: فعلاً غیرفعال به خواست صاحب پروژه (تا علت خطای ورود روی
# سیستم آن‌ها قطعی مشخص شود). برای بازگرداندن: LOGIN_REQUIRED = True کنید.
LOGIN_REQUIRED = False

WATCH_INTERVAL_SEC = 1.5          # بازهٔ پایش پوشه
STABLE_POLLS_BEFORE_READY = 2     # چند پایش متوالی سایز ثابت ← فایل کامل نوشته شده
