@echo off
chcp 65001 >nul
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - Build EXE and Offline Installer

echo Build EXE and offline installer - Windows x64
if not exist "Packaging\WebView2RuntimeInstallerX64.exe" (
  echo [ERROR] Microsoft WebView2 Evergreen Standalone Installer x64 is missing.
  echo Download it on an online PC from the official Microsoft WebView2 page.
  echo Rename it WebView2RuntimeInstallerX64.exe and place it in Packaging.
  echo Do not use the small online bootstrapper.
  pause
  exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python is missing on the build machine.
  pause
  exit /b 1
)
python -c "import struct,sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)"
if errorlevel 1 (
  echo [ERROR] Build with 64-bit Windows Python for the included x64 runtime.
  pause
  exit /b 1
)
call "Build-Exe.bat"
if errorlevel 1 exit /b 1
call "Build-Installer.bat"
if errorlevel 1 exit /b 1
copy /y "Packaging\WebView2RuntimeInstallerX64.exe" "dist\WebView2RuntimeInstallerX64.exe" >nul
if errorlevel 1 (
  echo [ERROR] Could not copy the offline WebView2 installer to dist.
  pause
  exit /b 1
)
echo.
echo Done: dist\ICTPrinter.exe and dist\ICTPrinter-Setup-*.exe
echo For standalone EXE install dist\WebView2RuntimeInstallerX64.exe first if needed.
echo The target PC may also require .NET Framework and a printer driver.
pause
exit /b 0
