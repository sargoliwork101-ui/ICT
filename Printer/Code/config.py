# -------------------------------------------------------------------
# Project: ICT Printer — چاپ خودکار نتیجهٔ تست ICT روی پرینترهای ویندوز
# Module: تنظیمات سراسری و مسیرهای برنامه
# Version: 1.48.0
# -------------------------------------------------------------------

import os

APP_NAME = "ICT Printer"
APP_VERSION = "1.66.143"

# ۱.۴۸.۰: ریشهٔ پرونده‌های همراه برنامه — در اجرای معمولی «پوشهٔ Printer»، در
# نسخهٔ exe همان پوشه‌ای که PyInstaller باز می‌کند (`sys._MEIPASS`).
import sys as _sys

BUNDLE_DIR = getattr(_sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# آیکون برنامه (همان .ico که exe با آن ساخته می‌شود — پنجره‌های Tk هم همین را می‌گیرند)
ICON_PATH = os.path.join(BUNDLE_DIR, "Assets", "ICTPrinter.ico")

# پوشهٔ دادهٔ کاربر (ویندوز: %APPDATA%\ICTPrinter) — دیتابیس تاریخچه و تنظیمات
APP_DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ICTPrinter")
DB_PATH = os.path.join(APP_DATA_DIR, "ict_printer.db")
# ۱.۶۶.۳۶ (مورد۱ فایل ایده‌ها): صف پایدار پایش — فقط در روش جدید استفاده می‌شود؛
# کنار همین دیتابیس اصلی می‌نشیند تا پاک‌سازی/پشتیبان برنامه آن را هم ببیند.
WATCH_QUEUE_DB = os.path.join(APP_DATA_DIR, "watch_queue.db")

DEFAULT_PASS_TEMPLATE = "QC PASSED\nDate: {date}\nTime: {time}"
DEFAULT_FAIL_TEMPLATE = "QC FAILED\nDate: {date}\nTime: {time}"
DEFAULT_TEST_TEXT = "ICT Printer\nچاپ آزمایشی موفق بود"

# صفحهٔ ورود/کاربران: از نسخه ۱.۲۸.۰ روشن است تا «کدِ کاربرِ لاگین‌شده» با
# متغیر {user} روی لیبل چاپ شود. برای خاموش‌کردن موقت: LOGIN_REQUIRED = False.
LOGIN_REQUIRED = True

# ۱.۶۶.۱۴۳: لایهٔ پشتیبانِ پایش (وقتی رویدادهای ویندوز در دسترس نیست) — سریع‌تر
# از قبل، چون آمادگیِ فایل با «بسته‌شدن قفل» سنجیده می‌شود نه با انتظارِ چند دوره.
WATCH_INTERVAL_SEC = 0.5          # بازهٔ پایش پوشه (لایهٔ پشتیبان)
# ۱.۶۶.۱۴۳: در ویندوز «بسته‌شدن فایل» فوراً تشخیص داده می‌شود؛ این عدد فقط
# برای لایهٔ پشتیبان/سیستم‌های دیگر است (۱ = یک بررسی + یک تأیید).
STABLE_POLLS_BEFORE_READY = 1     # چند پایش متوالی سایز ثابت ← فایل کامل نوشته شده
# ۱.۶۶.۸۳: اگر گزارش ناقص به نظر رسید (آخرین خط ناتمام/فایلِ باز)، این مدت
# صبر می‌کنیم؛ اگر همان فایل باز هم تغییر نکرد، برای اینکه هیچ گزارشی
# بی‌چاپ نماند، همان یک‌بار چاپ می‌شود (fail-open).
WATCH_INCOMPLETE_WAIT_SEC = 10.0
