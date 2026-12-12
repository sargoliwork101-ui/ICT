@echo off
chcp 65001 >nul
cd /d "%~dp0"
title ICT Printer - بازیابی امن رمز ادمین (با توکن)
python "Code\recovery_token.py"
pause
