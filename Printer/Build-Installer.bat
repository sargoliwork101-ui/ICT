@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - ساخت اینستالر (Setup)
echo ============================================================
echo    ICT Printer - ساخت فایل نصاب (Installer)
echo ============================================================
echo.

REM ---------- ۱) اگر exe هنوز ساخته نشده، اول Build-Exe را اجرا کن ----------
if not exist "dist\ICTPrinter.exe" (
  echo [اطلاع] فایل dist\ICTPrinter.exe پیدا نشد — اول exe ساخته می‌شود...
  call "Build-Exe.bat" %1
  if errorlevel 1 exit /b 1
  if not exist "dist\ICTPrinter.exe" (
    echo [خطا] ساخت exe انجام نشد؛ ساخت اینستالر متوقف شد.
    if /i not "%~1"=="--no-pause" pause
    exit /b 1
  )
)

if not exist "Packaging\WebView2RuntimeInstallerX64.exe" (
  echo [ERROR] Offline WebView2 Runtime x64 installer is missing.
  echo Run Build-All.bat to download it automatically, or download the official
  echo Evergreen Standalone Installer x64 from Microsoft, rename it
  echo WebView2RuntimeInstallerX64.exe, and place it in Packaging.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

REM ---------- ۲) پیدا کردن Inno Setup Compiler (ISCC.exe) ----------
set "ISCC="
for %%P in (
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  "%ProgramFiles%\Inno Setup 6\ISCC.exe"
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) do (
  if exist "%%~P" set "ISCC=%%~P"
)
if "%ISCC%"=="" (
  where ISCC >nul 2>nul && set "ISCC=ISCC"
)
if "%ISCC%"=="" (
  echo [خطا] برنامهٔ Inno Setup 6 روی این سیستم پیدا نشد.
  echo Inno Setup 6 را از jrsoftware.org/isinfo.php نصب کنید و دوباره این فایل را اجرا کنید.
  echo.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

echo --- ساخت اینستالر با Inno Setup ---
"%ISCC%" "Packaging\ICTPrinter.iss"
if errorlevel 1 (
  echo.
  echo [خطا] ساخت اینستالر ناموفق بود.
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)

echo.
echo ============================================================
echo  اینستالر آماده شد در پوشهٔ dist\
echo ============================================================
if /i not "%~1"=="--no-pause" if exist "dist" start "" "dist"
if /i not "%~1"=="--no-pause" pause
endlocal
exit /b 0
