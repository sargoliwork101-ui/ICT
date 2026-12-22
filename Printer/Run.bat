@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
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
git pull
echo.
echo --- نسخه ---
python "Printer\Code\printer_app.py" --version
echo.
python "Printer\Code\ui_launcher.py" --probe >nul 2>nul
if errorlevel 1 (
  echo [رابط تازه در دسترس نیست: pywebview نصب نیست] - رابط فعلی اجرا می‌شود.
  echo برای رابط تازه، یک‌بار این را بزنید:  pip install pywebview
  goto :tk
)
echo کدام رابط؟
echo   1) رابط تازه (WebView2)  - همهٔ امکانات؛ پیش‌فرض
echo   2) رابط فعلی (Tk)        - جایگزین
set /p CHOICE=انتخاب [1/2، پیش‌فرض 1]:
if "%CHOICE%"=="2" goto :tk
:ui
echo.
echo --- اجرا: رابط تازه (WebView2) ---
python "Printer\Code\ui_launcher.py"
if errorlevel 1 (
  echo.
  echo [خطا] رابط تازه بالا نیامد - خروجی بالا را کپی و برای پشتیبانی بفرستید.
  set /p FALLBACK=رابط فعلی (Tk) اجرا شود؟ [Y/N، پیش‌فرض Y]:
  if /i "%FALLBACK%"=="N" goto :end
  goto :tk
)
goto :end
:tk
echo.
echo --- اجرا: رابط فعلی (Tk) ---
python "Printer\Code\printer_app.py"
if errorlevel 1 (
  echo.
  echo [خطا] برنامه با خطا بسته شد - خروجی بالا را کپی و برای پشتیبانی بفرستید.
  pause
)
:end
exit /b 0
