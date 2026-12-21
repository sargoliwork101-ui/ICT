@echo off
chcp 65001 >nul
setlocal enableextensions
cd /d "%~dp0\.."
title ICT Printer - دانلود پیش‌نیازهای آفلاین ساخت exe
echo ============================================================
echo   دانلود همهٔ پیش‌نیازهای ساخت exe برای استفادهٔ کاملاً آفلاین
echo ============================================================
echo.

if not exist "Packaging\offline_wheels" mkdir "Packaging\offline_wheels"

python -m pip download --only-binary=:all: -d "Packaging\offline_wheels" pyinstaller pywebview pywin32 pillow segno pythonnet pymysql
if errorlevel 1 (
  echo.
  echo [خطا] دانلود پیش‌نیازها انجام نشد. اتصال اینترنت را بررسی کنید.
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  همهٔ فایل‌های .whl در Packaging\offline_wheels ذخیره شدند.
echo  از این به بعد Build-Exe.bat بدون نیاز به اینترنت exe می‌سازد.
echo ============================================================
pause
