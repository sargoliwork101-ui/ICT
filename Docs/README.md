# اسناد و مدارک ICT Printer

> این پوشه **اسناد اعتبارسنجی و راهنمای تست** است. خودِ برنامه در `Printer/` است.
> آخرین به‌روزرسانی: **۱۴۰۵/۰۹/۲۸ (2026-12-19) — نسخهٔ ۱.۶۶.۱۲۶**

---

## ۱) فهرست همهٔ اسناد

| سند | مسیر | چه چیزی می‌گوید |
|---|---|---|
| قابلیت‌ها و رفتار برنامه | [`Printer/README.md`](../Printer/README.md) | همهٔ قابلیت‌ها با نسخهٔ معرفی‌شان، وضعیت تست‌ها و محدودیت‌های صادقانه |
| تاریخچهٔ تغییرات | [`Printer/HISTORY.md`](../Printer/HISTORY.md) | دلیلِ هر تغییر، ریشهٔ ایرادها و نتیجهٔ تست‌ها (۲۷۴ بخش) |
| تصمیم‌های بسته | [`Printer/NOT_NEEDED.md`](../Printer/NOT_NEEDED.md) | چیزهایی که آگاهانه ساخته **نمی‌شوند** — دوباره باز نکنید |
| ایده‌ها | [`ایده ها/ایده‌های تازه.md`](../ایده%20ها/ایده‌های%20تازه.md) | دفتر ایده با تاریخ و وضعیت (هیچ کدی از ایده‌ها ساخته نمی‌شود مگر با تصمیم شما) |
| کارهای باقی‌مانده | [`ایده ها/کارهای باقی‌مانده ICT Printer.md`](../ایده%20ها/کارهای%20باقی‌مانده%20ICT%20Printer.md) | فهرست کارهای قطعی و انجام‌نشده |
| **چک‌لیست اعتبارسنجی** | [`Validation-Checklist.xlsx`](Validation-Checklist.xlsx) | **۱۰۴ آزمون دستی + ۸ سناریوی سرتاسری** با ستون وضعیت |
| سازندهٔ چک‌لیست | [`Build-Validation-Checklist.py`](Build-Validation-Checklist.py) | همان فهرست به‌صورت کد؛ با اجرای دوباره، اکسل بازتولید می‌شود |
| قوانین کار | [`WORK_RULES.md`](../WORK_RULES.md) | قوانین اجباری هر تغییر (تست، هیستوری، نسخه، ظاهر) |
| راهنمای درون‌برنامه | [`Printer/Code/guide_content.py`](../Printer/Code/guide_content.py) | همان راهنمای تب «راهنما» داخل خودِ برنامه |

---

## ۲) چک‌لیست اعتبارسنجی (اکسل)

فایل: **`Docs/Validation-Checklist.xlsx`** — برای تست **دستی** روی ویندوز.

### شیت‌ها
- **راهنما** — روش کار و معنای وضعیت‌ها.
- **چک‌لیست** — ۱۰۴ آزمون در ۱۶ بخش؛ ستون‌ها: شناسه، بخش، عنوان، پیش‌نیاز، مراحل،
  نتیجهٔ مورد انتظار، اولویت، وضعیت، تاریخ اجرا، اجراکننده، یادداشت. فیلتر و
  فریز سرستون دارد و «وضعیت» و «اولویت» فهرست کشویی‌اند (رنگ خودکار).
- **سناریوهای سرتاسری** — ۸ مسیر کامل (اولین اجرا، PASS/FAIL، والد و فرزند،
  قفل ادمین، آیکون، خطای چاپ، پشتیبان).
- **خلاصه** — شمارش هر بخش و درصد قبول، با فرمول (`COUNTIFS`) که خودش به‌روز می‌شود.

### بخش‌های چک‌لیست
| کد | بخش | تعداد |
|---|---|---|
| SET | ۱) نصب و راه‌اندازی | ۸ |
| AUT | ۲) ورود و نشست | ۷ |
| USR | ۳) کاربران و دسترسی‌ها (والد و فرزند، قفل ادمین) | ۱۳ |
| PRN | ۴) چاپ PASS و FAIL | ۱۰ |
| WIT | ۵) برگهٔ شاهد | ۶ |
| POS | ۶) جایگاه، پیش‌نمایش و آفست | ۷ |
| DED | ۷) ضدتکرار PASS و سهمیه | ۷ |
| WAT | ۸) پایش پوشه و صف | ۷ |
| HIS | ۹) تاریخچه و خروجی | ۶ |
| CFG | ۱۰) تنظیمات و ظاهر | ۶ |
| DRV | ۱۱) درایور و ابعاد کاغذ | ۵ |
| BAK | ۱۲) پشتیبان‌گیری و بازیابی | ۴ |
| ICO | ۱۳) آیکون و ظاهر ویندوز | ۵ |
| SEC | ۱۴) حریم و امنیت | ۵ |
| RTL | ۱۵) فارسی و راست‌به‌چپ | ۴ |
| PERF | ۱۶) کارایی و حجم | ۴ |

### بازتولید فایل
```bash
pip install openpyxl
python Docs/Build-Validation-Checklist.py
```
این کار همان فهرست را با تاریخ/نسخهٔ روز دوباره می‌سازد. ساختار فایل با
`Printer/Tester/test_validation_checklist.py` سنجیده می‌شود (شناسهٔ یکتا، ستون‌ها،
فهرست کشویی وضعیت، هم‌خوانی با اسکریپت سازنده).

---

## ۳) تست‌های خودکار — هر قسمت با چه چیزی سنجیده می‌شود

دو رانر اصلی (هر دو باید سبز باشند):

```bash
python -m unittest discover -s Printer/Tester -p "test_*.py"   # منطق ICT Printer
python -m unittest discover -s آنالایزر/Tester -p "test_*.py"   # آنالایزر (ICT Analyzer Pro)
node Printer/Tester/ui_tests/run_dom_tests.js                  # رابط WebView2 واقعی (jsdom)
```

آمار فعلی: **۲۴۶۵** آزمون در `Printer/Tester` (۱۱۵ فایل) · **۲۰۴** در `آنالایزر/Tester/` ·
**۷۸** چک DOM.

| بخش | آزمون‌های خودکارِ نگهبان | تعداد |
|---|---|---|
| نصب/بسته‌بندی/آفلاین | `test_packaging`, `test_offline_delivery`, `test_db_setup` | ۴۹ |
| ابزار ساخت | `test_build_toolchain` (آیکون‌سازِ سازگار با هر Pillow، کنسولِ cp1252، `PYTHONUTF8` در bat‌ها) | ۷ |
| آیکون | `test_icon_assets` (نبودِ زمینهٔ پرشده، لبهٔ شفاف، قاب در اندازه‌های کوچک، بازتولیدپذیری ساخت، بررسی پیش از exe، bat کش) | ۱۵ |
| ورود و نشست | `test_auth`, `test_login_window`, `test_session_bridge`, `test_recovery_token` | ۸۶ |
| کاربران و دسترسی | `test_users_admin_window`, `test_users_admin_tk_window`, `test_users_parent_child_policy`, `test_users_password_merge`, `test_users_save_persists`, `test_user_mgmt_rules`, `test_permissions`, `test_fine_access` | ۱۶۴ |
| کاربران در پل وب | `test_ui_bridge`, `test_desktop_api`, `test_operators_panel`, `test_logs_bridge` | ۱۴۵ |
| چاپ PASS/FAIL | `test_app_core`, `test_print_readiness`, `test_print_status`, `test_print_shift`, `test_print_consistency_regression`, `test_job_paper_never_shrinks`, `test_print_log` | ۱۴۴ |
| برگهٔ شاهد | `test_witness_bridge`, `test_witness_store`, `test_witness_match`, `test_witness_designer`, `test_witness_layout` | ۱۴۶ |
| جایگاه/پیش‌نمایش/آفست | `test_offset_clamp`, `test_position_bridge`, `test_position_axes`, `test_live_preview_regressions`, `test_preview_fill`, `test_preview_server`, `test_layout` | ۲۴۶ |
| ضدتکرار و سهمیه | `test_dup_auth`, `test_dup_conditions`, `test_dup_ui`, `test_dedup`, `test_missing_condition`, `test_db_printed_keys_pack` | ۹۹ |
| پایش پوشه و صف | `test_watcher`, `test_watch_bridge`, `test_watch_queue_worker`, `test_watch_queue_tk`, `test_watch_job_queue`, `test_incomplete_report` | ۱۴۶ |
| تاریخچه/آمار/CSV | `test_history_bridge`, `test_history_ui_summary`, `test_result_labels`, `test_db_write_paths`, `test_db_stats_daily` | ۱۲۵ |
| تنظیمات و ظاهر | `test_settings`, `test_settings_bridge`, `test_theme`, `test_theme_api`, `test_ui_look`, `test_ui_uniform_controls`, `test_modern_tk`, `test_responsive_layout` | ۲۹۳ |
| درایور و کاغذ | `test_driver`, `test_driver_bridge`, `test_driver_forms`, `test_devmode_pywin32`, `test_windows_devmode_objects`, `test_paper_size`, `test_measure`, `test_display_scale` | ۸۶ |
| پشتیبان و ایمنی داده | `test_backup`, `test_db_data_preservation`, `test_db_crash_safety`, `test_db_retention_forever` | ۶۳ |
| حریم و امنیت | `test_auth`, `test_recovery_token`, `test_db_user_links`, `test_logs_bridge` | ۸۳ |
| فارسی و RTL | `test_rtl`, `test_datetime_text`, `test_datetime_compact_formats`, `test_jalali` | ۱۱۴ |
| رابط (DOM واقعی) | `ui_tests/run_dom_tests.js` | ۷۸ |
| دفتر ایده | `test_ideas_log` (تاریخ و وضعیت هر ایده) | ۵ |
| این سند و اکسل | `test_validation_checklist` | ۸ |

> اعداد هم‌پوشانی دارند (یک فایل ممکن است چند بخش را بپوشاند)؛ جمعِ کل همان
> ۲۴۶۵ است، نه جمع این ستون.

---

## ۴) تفاوت تست خودکار و چک‌لیست دستی

- **خودکار** منطق را می‌سنجد (پارس، سیاست‌ها، دیتابیس، پل‌ها، DOM) و در محیط
  لینوکس اجرا می‌شود؛ **چاپ واقعی، درایور ویندوز، WebView2 بومی و ظاهر نهایی** را
  نمی‌تواند بسنجد.
- **دستی (اکسل)** همان چیزهایی است که فقط روی ویندوز واقعی معنا دارند: چاپ روی
  کاغذ، پرینتر خاموش، درایور، نصب، آیکون در نوار وظیفه، و مسیرهای کاربری.
- برای هر ایراد: شناسهٔ آزمون (مثل `USR-05`) + متن دیده‌شده در ستون «یادداشت» —
  همان شناسه در `HISTORY.md` مستند می‌شود.
