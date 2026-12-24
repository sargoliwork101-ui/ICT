# Tester — ICT Analyzer Pro

این پوشه شامل فایل‌ها و برنامه‌های پایتونی برای تست برنامه است.
طبق [قوانین کار](../../WORK_RULES.md)، برای هر تغییر اول باید فایل Tester ساخته شود، بعد تست اجرا شود تا کد خراب نشود.

## اجرای همه تست‌ها

از داخل پوشهٔ `Analyzer/`:

```bash
python Tester/run_all_tests.py
```

یا از ریشهٔ مخزن:

```bash
python Analyzer/Tester/run_all_tests.py
```

یا با unittest:

```bash
python -m unittest discover -s Tester -p "test_*.py" -v
```

یا با pytest (اگر نصب است):

```bash
pytest Tester/ -v
```

آخرین وضعیت: **۲۰۴ تست — همه پاس**.

## فایل‌ها

| فایل | چه چیزی را تست می‌کند |
|---|---|
| `test_file_parser.py` | پارسر فایل گزارش ICT، تبدیل واحدها، انکدینگ (UTF-8/Latin-1)، فرمت تاریخ |
| `test_comparator.py` | موتور مقایسه پترن (ADDED/REMOVED/MODIFIED، BOM، CRLF، نادیده‌گرفتن ستون) |
| `test_database.py` | دیتابیس: درج، تکراری‌نشدن، آمار، گزارش‌ها، clear، نمودارهای دیتابیس خالی |
| `test_analytics.py` | نمودارها و آمار داشبورد روی داده کاشته‌شده (top failures، error dist، پین‌ها…) |
| `test_reader.py` | همه فیلترها (تاریخ/وضعیت/نام/نتیجه/عدد با مقایسه)، صفحه‌بندی و مرتب‌سازی |
| `test_writer.py` | درج دسته‌ای، اسکیما (جداول و ایندکس‌ها)، migration idempotent، نگه‌داشتن گزارش‌های ناقص (B4) |
| `test_optimizer.py` | بهینه‌ساز آماری: Parse مقدار، Tukey، حدود نامتقارن، CPK، get_optimization_data |
| `test_scan_engine.py` | موتور اسکن: وضعیت، write_buffer، خط لوله parse→store، پوشه خالی |
| `test_security.py` | محافظ CSRF (لایه مبدأ + توکن برای delete_db) + محدودیت open_file به پوشه‌های ردیابی‌شده، ۱۲ تست امنیتی |
| `test_compare_xss.py` | خنثی‌سازی متنِ فایل در صفحهٔ مقایسه (escapeHtml) — رفع B2 |
| `test_api.py` | همه endpointها (صفحات، stats، reports، details، charts، export CSV، compare، delete_db، optimizer، تأیید/رد گزارش ناقص) |
| `test_incomplete.py` | جریان «گزارش ناقص» (B4): نگه‌داشتن، جزئیات ایرادها، تأیید/رد تکی و کلی |
| `test_frontend_static.py` | وجود فایل‌های کلیدی، عدم وجود CDN در تمپلیت‌ها، دارایی‌های آفلاین، سینتکس JS با node، پترن‌های نمونه، تست‌های صفحه راهنما (help.js/F1) |
| `test_docs.py` | نگهبان اسناد: وجود قانون‌های ۱ تا ۸ در قوانین_کار، بخش‌های هیستوری و وجود `requirements.txt` |
| `test_code_hygiene.py` | بهداشت کد: ممنوعیت `except:` برهنه، وجود logging فایلی در `app_logging.py`، نبود پیام خطای خام به کلاینت، پاکی pyflakes برای `Code/` |
| `test_modularity.py` | ماژولار بودن ساختار (۲۰۲۶-۱۲-۱۳): نازک‌ماندن `app.py`، پکیج `api_routes/`، وجود ماژول‌های جداشده، ثابت‌ماندن آدرس‌های URL |
| `run_all_tests.py` | اجرای یکجای همه تست‌ها با گزارش فارسی |
| `helpers.py` | ابزار مشترک تست (دیتابیس موقت، ساخت گزارش/ردیف نمونه، seed دیتاست مرجع) |
| `sample_data/` | داده نمونه برای تست |

## نکات مهم

- تست‌ها بدون اینترنت کار می‌کنند.
- دیتابیس تست موقت است و دیتابیس واقعی کاربر را تغییر نمی‌دهد (`APPDATA` به پوشه موقت هدایت می‌شود و بعد از ساخت نمونه، مقدار قبلی برگردانده می‌شود).
- در `test_api.py` قبل از ایمپورت اپ، `tkinter` به‌صورت Mock ساخته می‌شود (tkinter فقط روی ویندوز در دسترس است). هر تست دادهٔ اختصاصی با نام فایل یکتا seed می‌کند تا مستقل از ترتیب اجرا باشد.
- تست‌های API در صورت نبودن Flask با ذکر دلیل skip می‌شوند، نه خطای قرمز.
- **اسکن واقعی با multiprocessing** در این محیط لینوکسی قابل اجرا نیست (`multiprocessing.Manager()` در این سندباکس قفل می‌شود)؛ به‌جای آن خط لوله parse→store مستقیم تست می‌شود. روی ویندوز باید با پوشه واقعی هم تست شود.

## باگ‌های شناخته‌شده که تست‌ها آن‌ها را ثبت کرده‌اند

1. ~~**`api_routes.py` → `/api/optimizer/analyze` بدون پارامتر**~~ — **رفع شد در نسخه 27.23**: بدون `sampling_mode` مثل `newest` رفتار می‌کند (تست `test_optimizer_analyze_without_sampling_mode_defaults_to_newest`).
2. ~~**`api_routes.py` → `/api/optimizer/trend`**~~ — **رفع شد در نسخه 27.23**: مسیر مرده حذف شد و حالا 404 برمی‌گرداند (تست `test_optimizer_trend_route_removed`).
3. ~~سربرگ یتیم در `insert_batch_transactions`~~ — **رفع شد در نسخه 27.10** (B4): ردیف‌ها قبل از سربرگ ساخته می‌شوند و هر گزارش تراکنش جدا دارد (commit/rollback جدا — §۲۳ هیستوری)؛ گزارش‌های ناقص در لیست «در انتظار تأیید شما» نگه‌داشته می‌شوند و فقط بعد از تأیید کاربر (دانه‌دانه یا یکجا) با ردیف‌های سالم ثبت می‌شوند.
4. ~~فرمت تاریخ `MM/DD/YYYY`~~ — **رفع شد در نسخه 27.9** (B3): همه فرمت‌های استاندارد تاریخ پشتیبانی می‌شوند.
