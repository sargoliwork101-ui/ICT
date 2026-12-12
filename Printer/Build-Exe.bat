@echo off
chcp 65001 >nul
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - ساخت نسخهٔ exe
echo ============================================================
echo    ICT Printer - ساخت فایل اجرایی (exe)
echo ============================================================
echo.

REM ---------- ۱) پایتون هست؟ ----------
where python >nul 2>nul
if errorlevel 1 (
  echo [خطا] Python پیدا نشد.
  echo Python را از python.org نصب کنید و تیک «Add Python to PATH» را بزنید.
  echo.
  pause
  exit /b 1
)
echo --- نسخهٔ برنامه ---
python "Code\printer_app.py" --version
echo.

REM ---------- ۲) PyInstaller هست؟ اگر نه نصب کن ----------
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] PyInstaller نصب نیست - همین حالا نصب می‌شود...
  python -m pip install --upgrade pip >nul
  python -m pip install pyinstaller
  if errorlevel 1 (
    echo.
    echo [خطا] نصب PyInstaller انجام نشد. اینترنت/پروکسی را بررسی کنید.
    pause
    exit /b 1
  )
)

REM ---------- ۳) وابستگی‌های رابط تازه ----------
echo --- بررسی pywebview (رابط تازهٔ WebView2) ---
python -c "import webview" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pywebview نصب نیست - نصب می‌شود...
  python -m pip install -r "requirements-ui.txt"
)

REM ---------- ۴) آیکون ----------
if not exist "Assets\ICTPrinter.ico" (
  echo [هشدار] Assets\ICTPrinter.ico پیدا نشد - exe بدون آیکون ساخته می‌شود.
)

REM ---------- ۵) ساخت ----------
echo.
echo --- ساخت exe (چند دقیقه طول می‌کشد) ---
python -m PyInstaller --noconfirm --clean "Packaging\ICTPrinter.spec"
if errorlevel 1 (
  echo.
  echo [خطا] ساخت انجام نشد - متن خطای بالا را بفرستید.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  آماده شد:  dist\ICTPrinter\ICTPrinter.exe
echo  برای انتقال، کل پوشهٔ dist\ICTPrinter را کپی کنید (نه فقط exe را).
echo ============================================================
echo.
REM ---------- ۶) باز کردن پوشهٔ خروجی ----------
if exist "dist\ICTPrinter" start "" "dist\ICTPrinter"
pause
endlocal
exit /b 0
