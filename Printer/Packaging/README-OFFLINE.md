# راهنمای ساخت و اجرای کاملاً آفلاین `ICTPrinter.exe`

## ۱) اجرای برنامه (`dist\ICTPrinter\ICTPrinter.exe`) — ۱۰۰٪ آفلاین
وقتی `ICTPrinter.exe` ساخته شد، کل پوشهٔ `dist\ICTPrinter\` **کاملاً خودکفا و بدون نیاز به اینترنت** است:
- تمام فایل‌های رابط کاربری (`ui/`)، آیکون‌های SVG داخلی، فونت فارسی `Vazirmatn` (`Assets/fonts/`)، آیکون برنامه (`Assets/ICTPrinter.ico`)، SQLite و تمام کتابخانه‌های پایتون (`pywebview`، `pywin32`، `PIL`) داخل همان پوشه قرار می‌گیرند.
- هیچ درخواست اینترنتی یا CDN در برنامه وجود ندارد.
- روی ویندوز ۱۱ و ویندوز ۱۰ به‌روز، WebView2 به‌صورت پیش‌فرض نصب است؛ اگر روی ویندوز ۱۰ خیلی قدیمی نصب نباشد، برنامه به‌طور خودکار با رابط Tk باز می‌شود و همچنان آفلاین کار می‌کند.

## ۲) ساخت `exe` بدون اینترنت (`Build-Exe.bat`)
1. یک‌بار روی سیستمی که اینترنت دارد، فایل `Packaging\Download-Offline-Deps.bat` را اجرا کنید.
2. همهٔ فایل‌های `.whl` (`pyinstaller`، `pywebview`، `pywin32`، `pillow` و وابستگی‌هایشان) متناسب با همان نسخهٔ Python ویندوز در پوشهٔ `Packaging\offline_wheels\` ذخیره می‌شوند.
3. از آن به بعد، با اجرای `Build-Exe.bat` روی سیستم بدون اینترنت، اسکریپت به‌طور خودکار از `Packaging\offline_wheels\` با گزینهٔ `--no-index` نصب می‌کند و `dist\ICTPrinter\ICTPrinter.exe` را کاملاً آفلاین می‌سازد.
