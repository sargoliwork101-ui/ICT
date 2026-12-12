@echo off
chcp 65001 >nul
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - ساخت باینری بومی (Nuitka Native C/EXE)
echo ============================================================
echo    ICT Printer - کامپایل کامل به باینری بومی (Nuitka)
echo    (بدون فایل .py یا .pyc — غیرقابل دستکاری)
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [خطا] Python پیدا نشد.
  pause
  exit /b 1
)

python -c "import nuitka" >nul 2>nul
if errorlevel 1 (
  echo [اطلاع] Nuitka نصب نیست — در حال نصب...
  python -m pip install nuitka ordered-set zstandard
  if errorlevel 1 (
    echo [خطا] نصب Nuitka ناموفق بود.
    pause
    exit /b 1
  )
)

echo --- کامپایل به کد C و ساخت تک‌فایل باینری (چند دقیقه طول می‌کشد) ---
if not exist "dist" mkdir "dist"
python -m nuitka ^
  --standalone ^
  --onefile ^
  --onefile-no-compression ^
  --windows-console-mode=disable ^
  --windows-icon-from-ico="Assets\ICTPrinter.ico" ^
  --include-data-dir="ui=ui" ^
  --include-data-dir="Assets=Assets" ^
  --include-module=clr ^
  --include-module=webview.platforms.winforms ^
  --include-module=webview.platforms.edgechromium ^
  --include-package=pythonnet ^
  --include-package=clr_loader ^
  --include-package=cffi ^
  --include-module=_cffi_backend ^
  --include-package=bottle ^
  --include-package=proxy_tools ^
  --include-module=win32print ^
  --include-module=win32ui ^
  --include-module=win32con ^
  --include-module=win32api ^
  --include-module=pywintypes ^
  --output-dir="dist" ^
  --output-filename="ICTPrinter.exe" ^
  --remove-output ^
  "Code\ui_launcher.py"

if errorlevel 1 (
  echo.
  echo [خطا] کامپایل Nuitka ناموفق بود — متن خطای بالا را بررسی کنید.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  باینری بومی آماده شد:  dist\ICTPrinter.exe
echo  اکنون می‌توانید با Build-Installer.bat اینستالر را هم بسازید.
echo ============================================================
if exist "dist" start "" "dist"
pause
endlocal
exit /b 0
