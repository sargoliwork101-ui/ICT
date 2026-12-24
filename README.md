# ICT — مخزن دو برنامه + ابزار جانبی

این مخزن دو برنامهٔ مستقل دارد و یک ابزار جانبی. هر کدام پوشهٔ خودش را دارد:
کد، تست و اسنادش کنار هم است.

| پوشه | برنامه | چیست | تست |
|---|---|---|---|
| [`Analyzer/`](Analyzer/) | **ICT Analyzer Pro** | سامانهٔ وب تحلیل گزارش‌های تست ICT (اسکن، داشبورد، بهینه‌ساز حدود تست، مقایسهٔ پترن) — کاملاً آفلاین | `python Analyzer/Tester/run_all_tests.py` → ۲۰۴ تست |
| [`Printer/`](Printer/) | **ICT Printer** | چاپ خودکار لیبل نتیجهٔ تست ICT روی ویندوز (WebView2/Tk، بدون سرور) | `python Printer/Tester/run_all_tests.py` → ۲۴۶۵ تست + ۷۸ چک DOM |
| [`TokenGenerator/`](TokenGenerator/) | **ICT Token** | اپ آفلاین گوشی که هر ۶۰ ثانیه کد ۴ رقمی ادمین می‌سازد (Kotlin Multiplatform) | بیلد و تست خودکار با GitHub Actions — تب **Actions** |

## اجرای همهٔ تست‌ها از ریشهٔ مخزن

```bash
python Analyzer/Tester/run_all_tests.py       # آنالایزر — ۲۰۴ تست
python Printer/Tester/run_all_tests.py        # پرینتر — ۲۴۶۵ تست
node Printer/Tester/ui_tests/run_dom_tests.js # رابط WebView2 (jsdom) — ۷۸ چک
```

## اسناد

- [`Analyzer/README.md`](Analyzer/README.md) — معرفی، قابلیت‌ها، ساختار و اجرای آنالایزر
- [`Analyzer/HISTORY.md`](Analyzer/HISTORY.md) — تاریخچهٔ تغییرات آنالایزر
- [`Printer/README.md`](Printer/README.md) — معرفی، ساخت `exe`، نصب و عیب‌یابی پرینتر
- [`Printer/HISTORY.md`](Printer/HISTORY.md) — تاریخچهٔ تغییرات پرینتر
- [`Printer/Docs/README.md`](Printer/Docs/README.md) — فهرست اسناد اعتبارسنجی پرینتر و چک‌لیست دستی
- [`TokenGenerator/README.md`](TokenGenerator/README.md) — اپ کد ۴ رقمی ادمین: الگوریتم، بردارهای تست، گرفتن APK از Actions
- [`WORK_RULES.md`](WORK_RULES.md) — قوانین الزامی کار (مشترک هر دو برنامه)
- [`AGENTS.md`](AGENTS.md) — دستورهای عامل کدنویس

> **۱.۶۶.۱۳۰:** کد، تست و اسناد آنالایزر از ریشهٔ مخزن به پوشهٔ `Analyzer/` منتقل
> شد. ارجاع‌های مسیری در متن‌های تاریخی (`HISTORY.md`) همان مسیرهای قدیمی
> (`Code/…`، `Tester/…`) را دارند و فقط سابقهٔ تاریخی‌اند.
