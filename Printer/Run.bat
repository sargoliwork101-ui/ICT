@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ============================================
echo   ICT Printer - Launcher
echo ============================================
where python >nul 2>nul
if errorlevel 1 (
  echo [خطا] Python پیدا نشد.
  echo نصب کنید: https://www.python.org/downloads/  (تیک «Add Python to PATH» را بزنید)
  pause
  exit /b 1
)
echo --- git pull (latest) ---
git pull origin arena/538dc7b0-ict
echo.
echo --- نسخه ---
python "Printer\Code\printer_app.py" --version
echo.
python "Printer\Code\ui_launcher.py" --probe >nul 2>nul
if errorlevel 1 (
  echo [رابط تازه در دسترس نیست: pywebview نصب نیست] - رابط فعلی اجرا می‌شود.
  goto :tk
)
echo کدام رابط؟
echo   1) رابط تازه (WebView2)  - ظاهر مدرن؛ تنظیمات/تاریخچه هنوز در رابط فعلی است
echo   2) رابط فعلی (Tk)        - همهٔ پنجره‌ها
set /p CHOICE=انتخاب [1/2، پیش‌فرض 2]:
if "%CHOICE%"=="1" goto :ui
:tk
echo.
echo --- اجرا: رابط فعلی ---
python "Printer\Code\printer_app.py"
if errorlevel 1 (
  echo.
  echo [خطا] برنامه با خطا بسته شد - خروجی بالا را کپی و برای پشتیبانی بفرستید.
  pause
)
exit /b 0
:ui
echo.
echo --- اجرا: رابط تازه (WebView2) ---
python "Printer\Code\ui_launcher.py"
if errorlevel 1 (
  echo.
  echo [خطا] رابط تازه بالا نیامد. برای برگشت، همین فایل را دوباره اجرا و گزینهٔ ۲ را بزنید.
  pause
)
