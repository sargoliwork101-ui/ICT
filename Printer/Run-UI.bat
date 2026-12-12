@echo off
chcp 65001 >nul
cd /d "%~dp0Code"
echo رابط تازه (WebView2) — پنجرهٔ بومی، بدون مرورگر
python ui_launcher.py
if errorlevel 1 pause
