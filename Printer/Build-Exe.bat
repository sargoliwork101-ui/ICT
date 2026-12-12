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

REM ---------- ۲) حالت آفلاین (اگر پوشهٔ offline_wheels پر باشد) ----------
set "PIP_EXTRA="
if exist "Packaging\offline_wheels\*.whl" (
  echo [اطلاع] پیش‌نیازهای آفلاین در Packaging\offline_wheels پیدا شد - نصب بدون اینترنت...
  set "PIP_EXTRA=--no-index --find-links=Packaging\offline_wheels"
)

REM ---------- ۳) PyInstaller هست؟ اگر نه نصب کن ----------
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] PyInstaller نصب نیست - همین حالا نصب می‌شود...
  if "%PIP_EXTRA%"=="" python -m pip install --upgrade pip >nul
  python -m pip install pyinstaller %PIP_EXTRA%
  if errorlevel 1 (
    echo.
    echo [خطا] نصب PyInstaller انجام نشد.
    echo برای ساخت کاملاً آفلاین، یک‌بار Packaging\Download-Offline-Deps.bat را روی سیستم دارای اینترنت اجرا کنید.
    pause
    exit /b 1
  )
)

REM ---------- ۴) پیش‌نیاز QR Code (segno) هست؟ اگر نه نصب کن ----------
python -c "import segno" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] segno نصب نیست - همین حالا نصب می‌شود...
  python -m pip install segno %PIP_EXTRA%
  if errorlevel 1 (
    echo.
    echo [خطا] نصب segno انجام نشد.
    pause
    exit /b 1
  )
)

REM ---------- ۴) وابستگی‌های رابط تازه و چاپ ویندوز ----------
echo --- بررسی pywebview (رابط تازهٔ WebView2) ---
python -c "import webview" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pywebview نصب نیست - نصب می‌شود...
  python -m pip install %PIP_EXTRA% -r "requirements-ui.txt"
)
python -c "import win32print" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pywin32 نصب نیست - نصب می‌شود...
  python -m pip install %PIP_EXTRA% pywin32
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
echo  آماده شد (تک‌فایل باینری):  dist\ICTPrinter.exe
echo  هیچ فایل سورس یا HTML/JS کنار exe وجود ندارد.
echo ============================================================
echo.
REM ---------- ۶) باز کردن پوشهٔ خروجی ----------
if exist "dist" start "" "dist"
pause
endlocal
exit /b 0
