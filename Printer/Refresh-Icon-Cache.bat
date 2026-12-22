@echo off
chcp 65001 >nul
REM -------------------------------------------------------------------
REM Project: ICT Printer
REM Module: پاک‌کردن حافظهٔ آیکون ویندوز (رفع «آیکون قدیمی برنگشت»)
REM Version: 1.66.125
REM -------------------------------------------------------------------
REM چرا لازم است؟
REM   ویندوز آیکون هر فایل/میان‌بر را در حافظهٔ نهان (IconCache) نگه می‌دارد.
REM   بعد از نصبِ نسخهٔ تازه، اگر همان مسیر قبلی باشد، اغلب همان آیکون قدیمی
REM   (با گوشه‌های سفید) نشان داده می‌شود. این اسکریپت آن حافظه را پاک می‌کند.
REM
REM ترتیب کار:
REM   ۱) صبر تا بسته‌شدن برنامه (اگر باز باشد)
REM   ۲) بستنِ Explorer، پاک‌کردن فایل‌های حافظهٔ آیکون
REM   ۳) ie4uinit -show و بالا آوردن دوبارهٔ Explorer
REM
REM نکتهٔ مهم: اگر میان‌بر روی نوار وظیفه «Pin» شده باشد، آیکونِ خودِ Pin هم
REM در حافظه می‌ماند؛ یک‌بار Unpin و دوباره Pin کنید، یا میان‌برهای کهنه را از
REM دسکتاپ حذف کنید و نصب‌کننده دوباره بسازد.
REM -------------------------------------------------------------------

echo.
echo   ICT Printer — پاک‌کردن حافظهٔ آیکون ویندوز
echo   -------------------------------------------------
echo   قبل از اجرا مطمئن شوید نسخهٔ تازه (exe و نصب‌کننده) ساخته و نصب شده است.
echo.

echo [1/3] بستنِ برنامه و Explorer ...
taskkill /f /im ICTPrinter.exe >nul 2>&1
taskkill /f /im explorer.exe >nul 2>&1
timeout /t 2 /nobreak >nul

echo [2/3] پاک‌کردن فایل‌های حافظهٔ آیکون ...
del /a /f /q "%LOCALAPPDATA%\IconCache.db" >nul 2>&1
del /a /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache*.db" >nul 2>&1
del /a /f /q "%LOCALAPPDATA%\Microsoft\Windows\Explorer\thumbcache*.db" >nul 2>&1
if exist "%LOCALAPPDATA%\Packages" (
    for /d %%D in ("%LOCALAPPDATA%\Packages\*") do (
        del /a /f /q "%%D\SystemAppData\IconCache.db" >nul 2>&1
    )
)

echo [3/3] بازسازی حافظهٔ آیکون و بالا آوردن Explorer ...
ie4uinit.exe -show >nul 2>&1
start "" explorer.exe

echo.
echo   انجام شد.
echo   اگر آیکون هنوز قدیمی بود:
echo     - میان‌بر نوار وظیفه را Unpin و دوباره Pin کنید.
echo     - میان‌بر کهنهٔ دسکتاپ را پاک کنید و از منوی استارت دوباره بسازید.
echo     - یک‌بار سیستم را ری‌استارت کنید.
echo.
pause
