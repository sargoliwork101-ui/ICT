# ICT Analyzer Pro

> سامانه وب تحلیل گزارش‌های تست ICT (In-Circuit Tester) — اسکن خودکار، داشبورد آماری، بهینه‌ساز حدود تست و مقایسه هوشمند پترن‌ها

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-Web%20Framework-lightgrey.svg)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/SQLite-Database-003B57.svg)](https://www.sqlite.org/)
[![Version](https://img.shields.io/badge/Version-27.6-green.svg)](#)
[![Offline](https://img.shields.io/badge/Offline-Ready-orange.svg)](#)

---

## 📋 معرفی

**ICT Analyzer Pro** یک نرم‌افزار دسکتاپ/وب سبک است که برای تحلیل گزارش‌های خروجی دستگاه‌های **ICT** طراحی شده است. برنامه فایل‌های متنی گزارش تست (`.txt`) را از یک پوشه انتخابی اسکن می‌کند، آن‌ها را پارس و در دیتابیس SQLite ذخیره می‌کند و سپس در یک داشبورد تعاملی، آمار Yield، نمودارهای خرابی، روند روزانه و ابزارهای بهینه‌سازی حدود تست را نمایش می‌دهد.

برنامه به‌صورت **کاملاً آفلاین** کار می‌کند — تمام کتابخانه‌های فرانت‌اند (AG Grid، Chart.js، Font Awesome، فونت وزیرمتن) به‌صورت لوکال داخل پروژه قرار گرفته‌اند و نیازی به اینترنت ندارد. خروجی نهایی به‌صورت فایل اجرایی ویندوز (`.exe`) با PyInstaller ساخته می‌شود.

---

## ✨ قابلیت‌ها

### 🔍 اسکن و همگام‌سازی دیتابیس (Scan Engine)
- انتخاب پوشه گزارش‌ها با دیالوگ بومی ویندوز (`tkinter`)
- اسکن موازی چندپردازشی (Multiprocessing) با تخصیص هوشمند CPU — ۷۰٪ پارسر / ۳۰٪ رایتر
- مکانیزم **Dynamic Worker** که در صورت شلوغی صف نتایج، نقش پارسر را به رایتر تغییر می‌دهد
- نوشتن دسته‌ای (Batch) در دیتابیس برای سرعت بالا
- جلوگیری از ثبت تکراری با کلید یکتا `(filename, date, time)`
- پشتیبانی از چند انکدینگ: `utf-8` ،`latin-1` ،`cp1252`
- تبدیل واحدهای مهندسی (`p, n, u, m, k, meg, g, %`) به مقدار عددی

### 📊 داشبورد و گزارش‌ها
- آمار کلی: Total / Passed / Failed / Yield / Fail Rate
- جدول گزارش‌ها با **AG Grid** (مرتب‌سازی، فیلتر، صفحه‌بندی)
- فیلترهای پیشرفته: بازه تاریخ و ساعت، نام فایل، وضعیت، تعداد خطا، Device، Type، Step، Ideal، CH+/CH-، T+/T-، Meas، Error، Result
- جزئیات هر گزارش (لیست تست‌ها) با کلیک روی ردیف
- خروجی CSV با پشتیبانی از فارسی (BOM UTF-8)

### 📈 نمودارها (Chart.js)
- تفکیک خرابی‌ها بر اساس Type
- توزیع درصد خطا (بازه‌های ۰–۲٪، ۲–۵٪، ۵–۱۰٪، ۱۰–۲۰٪، ۲۰–۵۰٪، بالای ۵۰٪) — با کلیک روی هر ستون، جزئیات Deviceها نمایش داده می‌شود
- قطعات با بیشترین خرابی (Top Failures)
- روزهای دارای بیشترین خرابی
- روند روزانه Pass/Fail در کل بازه
- چاپ تکی یا یکجای نمودارها

### 🎯 بهینه‌ساز حدود تست (Optimizer)
- تحلیل آماری پیشرفته برای پیشنهاد حدود جدید تست
- نمونه‌برداری هوشمند: Random / Newest / Oldest (تا ۱۰۰٬۰۰۰ نمونه)
- حذف داده‌های پرت با فیلتر **IQR** قابل تنظیم (جداگانه برای بالا و پایین)
- میانگین مقاوم با روش **Tukey's Biweight**
- محاسبه حدود **نامتقارن (Asymmetric)** برای T+ و T- با سیگمای نیمه‌ای (Semi-Deviation)
- نمودار روند (Trend) برای هر Device/Step

### 🔀 مقایسه هوشمند پترن‌ها (Pattern Comparator)
- مقایسه دو فایل پترن قدیم/جدید (`.txt` / `.csv`) بر اساس کلید `Device`
- تشخیص تغییرات: `ADDED` / `REMOVED` / `MODIFIED`
- انتخاب ستون‌های موردنظر برای مقایسه (چک‌باکس) — ستون `Device` همیشه حفظ می‌شود
- نمایش خلاصه تغییرات و جزئیات هر تفاوت

### 🖥️ تجربه کاربری
- رابط فارسی/انگلیسی با فونت **وزیرمتن**
- خاموشی خودکار سرور پس از ۷۰ ثانیه عدم فعالیت (Heartbeat)
- باز شدن خودکار مرورگر هنگام اجرا (`http://127.0.0.1:5000`)
- ذخیره مسیر آخرین پوشه انتخاب‌شده در دیتابیس
- حالت آفلاین کامل — بدون نیاز به CDN یا اینترنت

---

## 🛠️ تکنولوژی‌ها

| بخش | تکنولوژی |
|---|---|
| زبان | Python 3.12 |
| فریم‌ورک وب | Flask (Blueprint برای API) |
| دیتابیس | SQLite (حالت WAL، ایندکس‌های بهینه) |
| پردازش موازی | `multiprocessing` + `queue` |
| فرانت‌اند | HTML / CSS / JavaScript |
| جدول داده | AG Grid Community v32 |
| نمودار | Chart.js + chartjs-plugin-datalabels |
| آیکون | Font Awesome 6 |
| فونت | وزیرمتن (Vazirmatn) |
| بیلد EXE | PyInstaller |
| نصاب ویندوز | Inno Setup |
| دیالوگ پوشه | tkinter (بومی ویندوز) |

---

## 📁 ساختار پروژه

```
ICT/
├── Code/                          # کد اصلی برنامه
│   ├── app.py                     # نقطه ورود — Flask، مسیرهای اصلی، Heartbeat
│   ├── api_routes.py              # Blueprint API: آمار، نمودارها، Optimizer، CSV
│   ├── scan_engine.py             # موتور اسکن چندپردازشی
│   ├── file_parser.py             # پارسر فایل‌های گزارش ICT (.txt)
│   ├── comparator_engine.py       # موتور مقایسه پترن‌ها
│   ├── database_manager.py        # Facade دیتابیس (ترکیب ماژول‌ها)
│   ├── database_modules/
│   │   ├── core.py                # اتصال، ساخت جدول‌ها، Migration، Config
│   │   ├── writer.py              # درج دسته‌ای گزارش‌ها و تست‌ها
│   │   ├── reader.py              # کوئری گزارش‌ها + فیلتر هوشمند
│   │   ├── analytics.py           # آمار داشبورد و داده نمودارها
│   │   └── optimizer.py           # تحلیل آماری و پیشنهاد حدود تست
│   ├── build_exe.py               # اسکریپت ساخت EXE با PyInstaller
│   ├── fix.py                     # اسکریپت آفلاین‌سازی و اصلاح مسیرهای استاتیک
│   ├── app_icon.ico               # آیکون برنامه
│   ├── ICT Analyzer Pro.spec      # مشخصات بیلد PyInstaller
│   ├── Installer/
│   │   └── setup.iss              # اسکریپت نصاب Inno Setup
│   ├── templates/
│   │   ├── index.html             # صفحه اصلی (داشبورد + جدول + فیلترها)
│   │   ├── compare.html           # صفحه مقایسه پترن‌ها
│   │   └── components/
│   │       ├── dashboard.html     # کامپوننت نمودارها
│   │       └── maintenance.html   # کامپوننت نگهداری
│   └── static/
│       ├── CSS/                   # style.css ،optimizer.css ،compare.css
│       ├── JS/                    # main.js ،dashboard.js ،optimizer.js ،compare.js ،maintenance.js
│       └── offline-assets/        # کتابخانه‌های آفلاین (AG Grid، Chart.js، فونت، آیکون)
├── Pattern/                       # فایل‌های نمونه پترن برای تست مقایسه
│   ├── pat1.txt
│   └── pat2.txt
├── offline-assets/                # نسخه پشتیبان از دارایی‌های آفلاین
└── README.md
```

---

## 🚀 راه‌اندازی

### پیش‌نیازها
- Python 3.12
- ویندوز (برای دیالوگ انتخاب پوشه و بیلد EXE)

### نصب وابستگی‌ها
```bash
pip install flask pyinstaller pillow requests
```

### اجرای حالت توسعه
```bash
cd Code
python app.py
```
برنامه روی `http://127.0.0.1:5000` اجرا می‌شود و مرورگر به‌صورت خودکار باز می‌شود.

### ساخت فایل اجرایی (EXE)
```bash
cd Code
python build_exe.py
```
خروجی در `Code/dist/ICT Analyzer Pro/` قرار می‌گیرد.

### ساخت نصاب ویندوز
1. ابتدا EXE را با دستور بالا بسازید.
2. اسکریپت `Code/Installer/setup.iss` را با Inno Setup کامپایل کنید.
3. فایل نصاب در `Code/Installer/Output/` ساخته می‌شود.

---

## 📖 راهنمای استفاده

1. **افزودن پوشه:** روی `Add Folder` کلیک کنید و پوشه‌ای که گزارش‌های ICT داخل آن است را انتخاب کنید.
2. **همگام‌سازی:** روی `Sync DB` کلیک کنید تا فایل‌های `.txt` اسکن و در دیتابیس ذخیره شوند. نوار پیشرفت وضعیت اسکن را نشان می‌دهد.
3. **مشاهده آمار:** داشبورد به‌صورت خودکار Total / Passed / Failed / Yield را نمایش می‌دهد.
4. **فیلتر کردن:** از نوار فیلتر (تاریخ، وضعیت، Device، Type و...) برای محدود کردن نتایج استفاده کنید.
5. **نمودارها:** نمودارهای تفکیک خرابی، توزیع خطا و روند روزانه در بخش داشبورد قرار دارند. روی ستون‌های نمودار توزیع خطا کلیک کنید تا جزئیات Deviceها را ببینید.
6. **بهینه‌ساز:** از بخش Optimizer برای تحلیل آماری و دریافت پیشنهاد حدود تست جدید استفاده کنید.
7. **مقایسه پترن:** روی `Compare Patterns` کلیک کنید، دو فایل پترن قدیم و جدید را انتخاب کنید، ستون‌های موردنظر را تیک بزنید و `شروع تحلیل` را بزنید.
8. **خروجی CSV:** گزارش‌های فیلترشده را به‌صورت CSV دانلود کنید.
9. **حذف دیتابیس:** دکمه `Wipe DB` تمام داده‌ها را پاک می‌کند (با تأیید).

---

## 🔌 API

| متد | مسیر | توضیح |
|---|---|---|
| `GET` | `/` | صفحه اصلی |
| `GET` | `/compare` | صفحه مقایسه پترن |
| `POST` | `/api/heartbeat` | ضربان مرورگر (جلوگیری از خاموشی) |
| `POST` | `/api/scan/start` | شروع اسکن پوشه |
| `GET` | `/api/scan/status` | وضعیت اسکن |
| `GET` | `/api/get_active_path` | مسیر فعال فعلی |
| `GET` | `/api/choose_folder_dialog` | باز کردن دیالوگ انتخاب پوشه |
| `POST` | `/api/open_file` | باز کردن فایل روی هاست |
| `POST` | `/api/delete_db` | پاک کردن کامل دیتابیس |
| `POST` | `/api/compare_files` | مقایسه دو فایل پترن |
| `GET` | `/api/stats` | آمار داشبورد |
| `GET` | `/api/reports` | لیست گزارش‌ها (صفحه‌بندی + مرتب‌سازی) |
| `GET` | `/api/details/<id>` | جزئیات یک گزارش |
| `GET` | `/api/charts/*` | داده نمودارها (top-failures، by-type، error-dist، date-fails، daily-trend، pin-stats و...) |
| `GET` | `/api/optimizer/analyze` | تحلیل بهینه‌ساز |
| `GET` | `/api/optimizer/trend` | روند Device/Step |
| `GET` | `/api/export_csv` | خروجی CSV گزارش‌ها |

همه APIهای گزارش و نمودار از فیلترهای یکسان پشتیبانی می‌کنند: `date_from`, `date_to`, `time_from`, `time_to`, `filename`, `status`, `count`, `device`, `type`, `error`, `step`, `ideal`, `meas`, `result`, `t_plus`, `t_minus`, `ch_plus`, `ch_minus`.

---

## 🗄️ دیتابیس

دیتابیس SQLite در مسیر زیر ساخته می‌شود (خارج از پوشه برنامه، برای حفظ داده هنگام به‌روزرسانی):

```
%APPDATA%/ICTAnalyzerPro/ict_data.db
```

### جدول‌ها
- **`reports`** — هر گزارش ICT: نام فایل، مسیر، تاریخ، ساعت، وضعیت (PASS/FAIL)، تعداد خطا
- **`test_rows`** — هر تست داخل گزارش: Step، Board، Type، Device، Ideal، STD، LC، CH+/CH-، T+/T-، Meas، Error%، Result
- **`app_config`** — تنظیمات برنامه (مثل آخرین مسیر انتخاب‌شده)

تنظیمات SQLite برای سرعت: `journal_mode=WAL` ،`synchronous=NORMAL` ،`cache_size=-128000` به همراه ایندکس روی تاریخ، نام فایل، وضعیت، Device، Type و Result.

---

## 📄 فرمت فایل گزارش ICT

پارسر فایل‌های متنی با ساختار زیر را می‌خواند:

```
Date: 12/01/2025
Time: 14:30:00
Status: FAIL
Step  Board  Type  Device  Ideal  CH+  CH-  LC  STD  T+  T-  Meas  Error%  Result
1     B1     R     R1      10K    ...  ...  ... 20   20  10.02K  0.2  PASS
...
```

مقادیر مهندسی مثل `10K`، `4.7u`، `680` به‌صورت خودکار به عدد تبدیل می‌شوند.

---

## 🔧 نگهداری و آفلاین‌سازی

اسکریپت `Code/fix.py` برای آفلاین‌سازی کامل استفاده می‌شود:
- دانلود AG Grid v32 به پوشه `offline-assets`
- اصلاح مسیرهای استاتیک در فایل‌های HTML
- حذف لینک‌های CDN و جلوگیری از لینک‌های تکراری

```bash
cd Code
python fix.py
```

---

## 📝 نسخه

- **نسخه فعلی:** 27.6 (نصاب) / 17.3 (هسته وب)
- **وضعیت:** Stable & Debuggable

---

## 👥 مشارکت

برای مشارکت در پروژه:
1. ریپو را Fork کنید.
2. یک Branch جدید بسازید.
3. تغییرات را Commit و Push کنید.
4. Pull Request باز کنید.

---

## 📄 لایسنس

این پروژه برای استفاده داخلی تیم ICT توسعه داده شده است.

---

<div dir="rtl">

## ❓ سوالات متداول

**چرا برنامه بعد از مدتی خودش بسته می‌شود؟**
مکانیزم Heartbeat برای جلوگیری از اجرای بیهوده سرور طراحی شده است. اگر مرورگر بیش از ۷۰ ثانیه ضربان نفرستد، سرور به‌صورت خودکار خاموش می‌شود.

**دیتابیس کجا ذخیره می‌شود؟**
در `%APPDATA%/ICTAnalyzerPro/ict_data.db` — بنابراین با به‌روزرسانی برنامه، داده‌ها حفظ می‌شوند.

**آیا به اینترنت نیاز دارد؟**
خیر. تمام کتابخانه‌ها به‌صورت آفلاین داخل پروژه هستند.

**فایل‌های تکراری اسکن می‌شوند؟**
خیر. کلید یکتا `(filename, date, time)` از ثبت دوباره جلوگیری می‌کند.

</div>
