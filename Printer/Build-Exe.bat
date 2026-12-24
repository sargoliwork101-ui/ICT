@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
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
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)
echo --- نسخهٔ برنامه ---
python -c "import sys; sys.path.insert(0, r'Code'); import config; print(config.APP_VERSION)"
echo.

REM ---------- ۲) حالت آفلاین (اگر پوشهٔ offline_wheels پر باشد) ----------
set "PIP_EXTRA="
if exist "Packaging\offline_wheels\*.whl" (
  echo [اطلاع] پیش‌نیازهای آفلاین در Packaging\offline_wheels پیدا شد - نصب بدون اینترنت...
  set "PIP_EXTRA=--no-index --find-links=Packaging\offline_wheels"
)

REM ---------- ۳) بررسی و نصب وابستگی‌های ساخت و چاپ ----------
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] PyInstaller نصب نیست - نصب می‌شود...
  python -m pip install pyinstaller %PIP_EXTRA%
  if errorlevel 1 goto :dependency_error
)
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 goto :dependency_error

python -c "import segno" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] segno نصب نیست - نصب می‌شود...
  python -m pip install segno %PIP_EXTRA%
  if errorlevel 1 goto :dependency_error
)
python -c "import segno" >nul 2>nul
if errorlevel 1 goto :dependency_error

python -c "import webview" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pywebview نصب نیست - وابستگی‌های رابط نصب می‌شوند...
  python -m pip install %PIP_EXTRA% -r "requirements-ui.txt"
  if errorlevel 1 goto :dependency_error
)
python -c "import webview" >nul 2>nul
if errorlevel 1 goto :dependency_error

REM Pillow باید مستقل از pywebview بررسی شود؛ طراح لیبل و چاپ به آن نیاز دارند.
python -c "from PIL import Image, ImageDraw, ImageFont, ImageWin" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] Pillow نصب نیست یا ناقص است - نصب می‌شود...
  python -m pip install pillow %PIP_EXTRA%
  if errorlevel 1 goto :dependency_error
)
python -c "from PIL import Image, ImageDraw, ImageFont, ImageWin" >nul 2>nul
if errorlevel 1 goto :dependency_error

python -c "import win32print, win32ui, win32con, win32api, pywintypes" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pywin32 نصب نیست یا ناقص است - نصب می‌شود...
  python -m pip install %PIP_EXTRA% pywin32
  if errorlevel 1 goto :dependency_error
)
python -c "import win32print, win32ui, win32con, win32api, pywintypes" >nul 2>nul
if errorlevel 1 goto :dependency_error

REM WebView2 به pythonnet/clr نیاز دارد؛ خرابی آن را قبل از بسته‌بندی گزارش کن.
python -c "import clr" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] pythonnet/clr در دسترس نیست - نصب pythonnet بررسی می‌شود...
  python -m pip install pythonnet %PIP_EXTRA%
  if errorlevel 1 goto :dependency_error
)
python -c "import clr" >nul 2>nul
if errorlevel 1 (
  echo [خطا] pythonnet/clr اجرا نشد؛ نصب .NET را بررسی کنید.
  goto :dependency_error
)

REM ---------- ۴) آیکون: همیشه از نو ساخته و بررسی می‌شود ----------
REM ۱.۶۶.۱۲۷: ریشهٔ «آیکون با مربع سفید روی دسکتاپ» این بود که exe با فایل ico
REM قدیمی ساخته می‌شد. حالا قبل از هر ساخت، آیکون‌ها از تصویر مادر بازتولید و
REM سپس با Check-Icon.py بررسی می‌شوند؛ اگر معیوب باشند ساخت متوقف می‌شود.
echo --- ساخت و بررسی آیکون برنامه ---
if exist "Assets\icon-source-1024.png" (
  python Build-Icon.py
  if errorlevel 1 (
    echo [هشدار] ساخت آیکون انجام نشد - از فایل‌های موجود استفاده می‌شود.
  )
) else (
  echo [هشدار] Assets\icon-source-1024.png نیست - آیکون‌های موجود استفاده می‌شوند.
)
if not exist "Assets\ICTPrinter.ico" (
  echo [خطا] Assets\ICTPrinter.ico پیدا نشد.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)
python Check-Icon.py --no-preview
if errorlevel 1 (
  echo.
  echo [خطا] آیکون برنامه سالم نیست - ساخت متوقف شد تا exe با آیکون معیوب ساخته نشود.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

REM ---------- ۵) ساخت ----------
echo.
echo --- ساخت exe (چند دقیقه طول می‌کشد) ---
python -m PyInstaller --noconfirm --clean "Packaging\ICTPrinter.spec"
if errorlevel 1 (
  echo.
  echo [خطا] ساخت انجام نشد - متن خطای بالا را بفرستید.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

if not exist "dist\ICTPrinter.exe" (
  echo [خطا] فایل خروجی dist\ICTPrinter.exe پیدا نشد.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

echo.
echo ============================================================
echo  آماده شد (تک‌فایل باینری):  dist\ICTPrinter.exe
echo  هیچ فایل سورس یا HTML/JS کنار exe وجود ندارد.
echo ============================================================
echo.
REM ---------- ۶) باز کردن پوشهٔ خروجی ----------
if /i not "%~1"=="--no-pause" if exist "dist" start "" "dist"
if /i not "%~1"=="--no-pause" pause
endlocal
exit /b 0

:dependency_error
echo.
echo [خطا] نصب یا بررسی وابستگی‌ها انجام نشد؛ ساخت متوقف شد.
echo خروجی خطا را بررسی کنید. برای ساخت آفلاین از Packaging\Download-Offline-Deps.bat استفاده کنید.
if /i not "%~1"=="--no-pause" pause
exit /b 1
