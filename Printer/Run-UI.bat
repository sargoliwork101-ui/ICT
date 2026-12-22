@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0Code"
echo رابط تازه (WebView2) — پنجرهٔ بومی، بدون مرورگر
python ui_launcher.py
if errorlevel 1 pause
