@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - ساخت تک‌فایل باینری بومی (Nuitka PYD + PyInstaller Onefile)
echo ============================================================
echo    ICT Printer - کامپایل کد برنامه به باینری بومی (.pyd)
echo    + بسته‌بندی تک‌فایل (ICTPrinter.exe) سازگار با WebView2
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [خطا] Python پیدا نشد.
  pause
  exit /b 1
)

REM ---------- ۱) بررسی Nuitka و PyInstaller ----------
python -c "import nuitka" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] در حال نصب Nuitka...
  python -m pip install nuitka ordered-set
  if errorlevel 1 ( pause & exit /b 1 )
)
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] در حال نصب PyInstaller...
  python -m pip install pyinstaller
  if errorlevel 1 ( pause & exit /b 1 )
)
python -c "import segno" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] در حال نصب segno (برای تولید QR Code)...
  python -m pip install segno
  if errorlevel 1 ( pause & exit /b 1 )
)

REM ---------- ۲) کامپایل همهٔ ماژول‌های Code\*.py به باینری بومی (.pyd) ----------
echo.
echo --- مرحله ۱ از ۲: کامپایل ماژول‌های برنامه به باینری بومی (.pyd) ---
if exist "build_pyd" rmdir /s /q "build_pyd"
mkdir "build_pyd"

for %%F in (Code\*.py) do (
  if /I not "%%~nxF"=="ui_launcher.py" if /I not "%%~nxF"=="__init__.py" (
    echo   کامپایل %%~nxF ...
    python -m nuitka --module --output-dir="build_pyd" --remove-output "%%F"
    if errorlevel 1 (
      echo [خطا] کامپایل %%~nxF ناموفق بود.
      pause
      exit /b 1
    )
  )
)

REM ---------- ۳) ساخت تک‌فایل EXE با PyInstaller (سازگار ۱۰۰٪ با pythonnet/WebView2) ----------
echo.
echo --- مرحله ۲ از ۲: بسته‌بندی تک‌فایل باینری (dist\ICTPrinter.exe) ---
copy /y "Code\ui_launcher.py" "build_pyd\ui_launcher.py" >nul

python -m PyInstaller --noconfirm --clean --onefile --noconsole ^
  --name "ICTPrinter" ^
  --icon "Assets\ICTPrinter.ico" ^
  --paths "build_pyd" ^
  --add-data "ui;ui" ^
  --add-data "Assets;Assets" ^
  --hidden-import "webview" ^
  --hidden-import "webview.platforms.winforms" ^
  --hidden-import "webview.platforms.edgechromium" ^
  --hidden-import "clr" ^
  --hidden-import "pythonnet" ^
  --hidden-import "win32print" ^
  --hidden-import "win32ui" ^
  --hidden-import "win32con" ^
  --hidden-import "win32api" ^
  --hidden-import "pywintypes" ^
  --hidden-import "PIL" ^
  --hidden-import "PIL.Image" ^
  --hidden-import "segno" ^
  "build_pyd\ui_launcher.py"

set "BUILD_ERR=%errorlevel%"
rmdir /s /q "build_pyd" 2>nul
if exist "ICTPrinter.spec" del /q "ICTPrinter.spec" 2>nul

if not "%BUILD_ERR%"=="0" (
  echo.
  echo [خطا] بسته‌بندی نهایی ناموفق بود.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  باینری بومی آماده شد:  dist\ICTPrinter.exe
echo  (کل منطق برنامه به .pyd بومی کامپایل شده + سازگار با WebView2)
echo ============================================================
if exist "dist" start "" "dist"
pause
endlocal
exit /b 0
