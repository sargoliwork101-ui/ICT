@echo off
chcp 65001 >nul
rem --- خروجیِ پایتون همیشه UTF-8 باشد (کنسول ویندوز cp1252 است و چاپِ فارسی می‌شکند) ---
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
setlocal enableextensions
cd /d "%~dp0"
title ICT Printer - Build EXE and Offline Installer

rem ============================================================
rem Logging: everything printed by this build is also written to
rem Build-All.log next to this file. The log is cleared and
rem rewritten on every run, so it can be sent when a build fails.
rem Key progress lines are also mirrored to the console (>CON)
rem so the window does not look stuck while output is logged.
rem ============================================================
if /i "%~1"=="--log" goto :main
set "LOG=%~dp0Build-All.log"
set "SELF=%~f0"
> "%LOG%" echo ============================================================
>> "%LOG%" echo ICT Printer Build-All - started %date% %time%
>> "%LOG%" echo Log file: %LOG%
>> "%LOG%" echo ============================================================
echo Building... please wait.
echo Output is shown below and also saved to: %LOG%
echo.
call "%SELF%" --log >> "%LOG%" 2>&1
set "RC=%errorlevel%"
>> "%LOG%" echo ============================================================
>> "%LOG%" echo ICT Printer Build-All - finished %date% %time% - exit code %RC%
>> "%LOG%" echo ============================================================
type "%LOG%"
echo.
echo ============================================================
echo Log saved to: %LOG%
echo Send this file if something went wrong.
echo ============================================================
pause
exit /b %RC%

:main
echo Build EXE and offline installer - Windows x64
echo Build EXE and offline installer - Windows x64 >CON
if not exist "Packaging\WebView2RuntimeInstallerX64.exe" (
  call :ensure_webview2
  if errorlevel 1 exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python is missing on the build machine.
  echo [ERROR] Python is missing on the build machine. >CON
  exit /b 1
)
python -c "import struct,sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)"
if errorlevel 1 (
  echo [ERROR] Build with 64-bit Windows Python for the included x64 runtime.
  echo [ERROR] Build with 64-bit Windows Python for the included x64 runtime. >CON
  exit /b 1
)

rem ---- Skip rebuild when nothing changed ----
call :compute_hash
set "SAVEDHASH="
if exist "%~dp0.build-hash" set /p SAVEDHASH=< "%~dp0.build-hash"
for /f "tokens=3" %%V in ('findstr /c:"#define MyAppVersion" "%~dp0Packaging\ICTPrinter.iss"') do set "VER=%%V"
set "VER=%VER:"=%"
if not "%CURHASH%"=="" if "%SAVEDHASH%"=="%CURHASH%" if exist "dist\ICTPrinter.exe" if exist "dist\ICTPrinter-Setup-%VER%.exe" (
  copy /y "Packaging\WebView2RuntimeInstallerX64.exe" "dist\WebView2RuntimeInstallerX64.exe" >nul
  echo [INFO] Nothing changed since last build - skipping EXE and installer rebuild.
  echo [INFO] Nothing changed since last build - skipping EXE and installer rebuild. >CON
  echo [INFO] Outputs are already in dist\.
  exit /b 0
)

rem ---- Clean dist\ so no stale outputs remain ----
if exist "dist" rmdir /s /q "dist"
mkdir "dist" >nul 2>nul

rem ---- Build with per-stage timing ----
call :now_ticks T0
echo [INFO] Building EXE... started %time%
echo [INFO] Building EXE... started %time% >CON
call "Build-Exe.bat" --no-pause
if errorlevel 1 exit /b 1
call :elapsed %T0% "Building EXE"
call :now_ticks T1
echo [INFO] Building installer... started %time%
echo [INFO] Building installer... started %time% >CON
call "Build-Installer.bat" --no-pause
if errorlevel 1 exit /b 1
call :elapsed %T1% "Building installer"
copy /y "Packaging\WebView2RuntimeInstallerX64.exe" "dist\WebView2RuntimeInstallerX64.exe" >nul
if errorlevel 1 (
  echo [ERROR] Could not copy the offline WebView2 installer to dist.
  echo [ERROR] Could not copy the offline WebView2 installer to dist. >CON
  exit /b 1
)
echo %CURHASH%> "%~dp0.build-hash"
echo.
echo Done: dist\ICTPrinter.exe and dist\ICTPrinter-Setup-*.exe
echo Done: dist\ICTPrinter.exe and dist\ICTPrinter-Setup-*.exe >CON
echo For standalone EXE install dist\WebView2RuntimeInstallerX64.exe first if needed.
echo The target PC may also require .NET Framework and a printer driver.
call :elapsed %T0% "Total build"
exit /b 0

:ensure_webview2
set "WV2_URL=https://go.microsoft.com/fwlink/?linkid=2124701"
set "WV2_OUT=Packaging\WebView2RuntimeInstallerX64.exe"
set "WV2_TMP=Packaging\WebView2RuntimeInstallerX64.exe.part"
set "MAX_TRIES=5"
set "TRY_NUM=0"
set "FRESH_RETRIED=0"
set "USE_CURL=0"

where curl.exe >nul 2>nul
if not errorlevel 1 set "USE_CURL=1"

echo [INFO] Downloading Microsoft WebView2 Evergreen Standalone Installer x64:
echo [INFO] Downloading Microsoft WebView2 Evergreen Standalone Installer x64: >CON
echo        %WV2_URL%
echo [INFO] Please wait; interrupted downloads will automatically resume.
echo.

:wv2_start_attempts
set "TRY_NUM=0"
if "%USE_CURL%"=="1" goto :wv2_curl_loop
goto :wv2_ps_loop

:wv2_curl_loop
set /a TRY_NUM+=1
if exist "%WV2_TMP%" (
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(resuming download^)...
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(resuming download^)... >CON
) else (
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(downloading^)...
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(downloading^)... >CON
)
curl.exe -fL -C - --connect-timeout 20 --speed-limit 1024 --speed-time 30 -o "%WV2_TMP%" "%WV2_URL%"
set "CURL_RC=%errorlevel%"
if "%CURL_RC%"=="0" goto :wv2_verify
if "%CURL_RC%"=="33" (
  echo [INFO] Server rejected resume range; restarting partial file...
  if exist "%WV2_TMP%" del /f /q "%WV2_TMP%" >nul 2>nul
)
if "%CURL_RC%"=="22" (
  if exist "%WV2_TMP%" (
    echo [INFO] Restarting partial file after HTTP %CURL_RC%...
    del /f /q "%WV2_TMP%" >nul 2>nul
  )
)
if %TRY_NUM% GEQ %MAX_TRIES% goto :wv2_ask_retry
echo [INFO] Connection interrupted. Resuming in 5 seconds...
ping -n 6 127.0.0.1 >nul
goto :wv2_curl_loop

:wv2_ps_loop
set /a TRY_NUM+=1
echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(downloading with PowerShell^)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -UseBasicParsing -Uri $env:WV2_URL -OutFile $env:WV2_TMP } catch { Write-Host ('[INFO] Download interrupted: ' + $_.Exception.Message); exit 1 }"
if not errorlevel 1 goto :wv2_verify
if %TRY_NUM% GEQ %MAX_TRIES% goto :wv2_ask_retry
echo [INFO] Retrying in 5 seconds...
ping -n 6 127.0.0.1 >nul
goto :wv2_ps_loop

:wv2_ask_retry
echo.
echo [INFO] Could not finish the download after %MAX_TRIES% attempts.
echo [INFO] Could not finish the download after %MAX_TRIES% attempts. >CON
if exist "%WV2_TMP%" (
  echo [INFO] Progress was saved at %WV2_TMP% and will resume on retry.
)
echo Manual option ^(if this PC is offline^): download "Evergreen Standalone Installer" x64 from
echo   https://developer.microsoft.com/en-us/microsoft-edge/webview2/
echo rename it WebView2RuntimeInstallerX64.exe and place it in Printer\Packaging\.
echo.
echo Try downloading again? (Y = yes, N = exit): >CON
choice /c YN /n /m "Try downloading again? (Y = yes, N = exit): "
if errorlevel 2 goto :wv2_cancelled
if errorlevel 1 (
  echo.
  goto :wv2_start_attempts
)
goto :wv2_cancelled

:wv2_cancelled
echo [INFO] Stopped by user. Partial file ^(if any^) was kept for next time.
exit /b 1

:wv2_verify
echo [INFO] Verifying installer size and Microsoft Authenticode signature...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; if (-not (Test-Path -LiteralPath $env:WV2_TMP)) { throw 'Downloaded file is missing.' }; $len=(Get-Item -LiteralPath $env:WV2_TMP).Length; if ($len -lt 52428800) { throw ('File is too small (' + $len + ' bytes). Expected full Evergreen Standalone x64 installer, not bootstrapper.') }; $sig=Get-AuthenticodeSignature -LiteralPath $env:WV2_TMP; if ($sig.Status -ne 'Valid') { throw ('Invalid digital signature status: ' + $sig.Status) }; if (-not $sig.SignerCertificate -or $sig.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { throw ('Unexpected signer: ' + ($sig.SignerCertificate.Subject)) }; Write-Host ('[OK] Verified Microsoft signature (' + [math]::Round($len / 1MB, 1) + ' MB).')"
if errorlevel 1 goto :wv2_fail_verify

move /y "%WV2_TMP%" "%WV2_OUT%" >nul
if errorlevel 1 goto :wv2_fail_move

echo [OK] Saved to %WV2_OUT%
echo [OK] Saved to %WV2_OUT% >CON
exit /b 0

:wv2_fail_verify
if exist "%WV2_TMP%" del /f /q "%WV2_TMP%" >nul 2>nul
if "%FRESH_RETRIED%"=="0" (
  set "FRESH_RETRIED=1"
  echo [INFO] Downloaded file could not be verified ^(possibly stale partial file^). Starting a fresh download...
  goto :wv2_start_attempts
)
echo.
echo [INFO] Downloaded WebView2 file failed size or signature verification and was removed.
echo Try downloading again from scratch? (Y = yes, N = exit): >CON
choice /c YN /n /m "Try downloading again from scratch? (Y = yes, N = exit): "
if errorlevel 2 goto :wv2_cancelled
if errorlevel 1 (
  set "FRESH_RETRIED=0"
  echo.
  goto :wv2_start_attempts
)
goto :wv2_cancelled

:wv2_fail_move
echo.
echo [ERROR] Could not move verified file to %WV2_OUT%.
exit /b 1

:compute_hash
rem Combined SHA256 of every build input (sources, UI, assets, wheels,
rem spec/iss/bat files) plus the WebView2 installer. Stored in
rem .build-hash next to this file after a successful build.
set "SRCLIST=%TEMP%\ict_build_srclist.txt"
set "CONCAT=%TEMP%\ict_build_concat.bin"
> "%SRCLIST%" echo.
> "%CONCAT%" echo.
for /r "%~dp0Code" %%F in (*.py *.js *.css *.html *.ico *.png) do echo %%F>> "%SRCLIST%"
for /r "%~dp0ui" %%F in (*.js *.css *.html *.png *.ico) do echo %%F>> "%SRCLIST%"
for /r "%~dp0Assets" %%F in (*.ico *.png) do echo %%F>> "%SRCLIST%"
for /r "%~dp0Packaging\offline_wheels" %%F in (*.whl) do echo %%F>> "%SRCLIST%"
echo %~dp0Packaging\ICTPrinter.iss>> "%SRCLIST%"
echo %~dp0Packaging\ICTPrinter.spec>> "%SRCLIST%"
echo %~dp0Build-Exe.bat>> "%SRCLIST%"
echo %~dp0Build-Installer.bat>> "%SRCLIST%"
echo %~dp0Build-All.bat>> "%SRCLIST%"
for %%F in ("%~dp0requirements*.txt") do echo %%F>> "%SRCLIST%"
for /f "usebackq delims=" %%F in ("%SRCLIST%") do copy /b "%CONCAT%"+"%%F" "%CONCAT%" >nul
for /f "tokens=*" %%H in ('certutil -hashfile "%CONCAT%" SHA256 ^| findstr /v /c:"CertUtil" /c:"hash of file"') do set "SRCHASH=%%H"
set "SRCHASH=%SRCHASH: =%"
for /f "tokens=*" %%H in ('certutil -hashfile "%~dp0Packaging\WebView2RuntimeInstallerX64.exe" SHA256 ^| findstr /v /c:"CertUtil" /c:"hash of file"') do set "WV2HASH=%%H"
set "WV2HASH=%WV2HASH: =%"
set "CURHASH=%SRCHASH%-%WV2HASH%"
del /f /q "%SRCLIST%" "%CONCAT%" >nul 2>nul
exit /b 0

:now_ticks
for /f %%S in ('powershell -NoProfile -Command "[Diagnostics.Stopwatch]::GetTimestamp()"') do set "%~1=%%S"
exit /b 0

:elapsed
for /f "tokens=*" %%D in ('powershell -NoProfile -Command "[math]::Round(([Diagnostics.Stopwatch]::GetTimestamp() - %~1) / [Diagnostics.Stopwatch]::Frequency, 1)"') do (
  echo [INFO] %~2 took %%D seconds
  echo [INFO] %~2 took %%D seconds >CON
)
exit /b 0
