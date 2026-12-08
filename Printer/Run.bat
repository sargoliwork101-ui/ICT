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
git pull origin arena/6dc892d5-ict
echo.
echo --- نسخه ---
python "Printer\Code\printer_app.py" --version
echo.
echo --- اجرا ---
python "Printer\Code\printer_app.py"
if errorlevel 1 (
  echo.
  echo [خطا] برنامه با خطا بسته شد - خروجی بالا را کپی و برای پشتیبانی بفرستید.
  pause
)
