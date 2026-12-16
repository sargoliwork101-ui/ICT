@echo off
chcp 65001 >nul
setlocal enableextensions
cd /d "%~dp0.."
title ICT Printer - Download WebView2 Evergreen Standalone x64

set "WV2_URL=https://go.microsoft.com/fwlink/?linkid=2124701"
set "WV2_OUT=Packaging\WebView2RuntimeInstallerX64.exe"
set "WV2_TMP=Packaging\WebView2RuntimeInstallerX64.exe.part"
set "NO_PAUSE=0"
set "MAX_TRIES=5"
set "TRY_NUM=0"
set "FRESH_RETRIED=0"
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"

if exist "%WV2_OUT%" (
  echo [INFO] Found existing %WV2_OUT%. Skipping download.
  goto :ok
)

echo [INFO] Downloading Microsoft WebView2 Evergreen Standalone Installer x64:
echo        %WV2_URL%
echo.

where curl.exe >nul 2>nul
if errorlevel 1 goto :download_ps

:curl_loop
set /a TRY_NUM+=1
if exist "%WV2_TMP%" (
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(resuming partial download with curl.exe^)...
) else (
  echo [INFO] Attempt %TRY_NUM% of %MAX_TRIES% ^(downloading with curl.exe^)...
)
curl.exe -fL -C - --connect-timeout 20 --speed-limit 1024 --speed-time 30 -o "%WV2_TMP%" "%WV2_URL%"
set "CURL_RC=%errorlevel%"
if "%CURL_RC%"=="0" goto :verify
if "%CURL_RC%"=="33" (
  echo [WARN] Server rejected resume range ^(code 33^); restarting partial file...
  if exist "%WV2_TMP%" del /f /q "%WV2_TMP%" >nul 2>nul
)
if "%CURL_RC%"=="22" (
  if exist "%WV2_TMP%" (
    echo [WARN] HTTP error ^(code 22^) while resuming; restarting partial file...
    del /f /q "%WV2_TMP%" >nul 2>nul
  )
)
if %TRY_NUM% GEQ %MAX_TRIES% (
  echo [WARN] curl.exe failed after %MAX_TRIES% attempts; trying PowerShell...
  goto :download_ps
)
echo [WARN] Download interrupted ^(curl code %CURL_RC%^). Keeping partial file and retrying in 5s...
ping -n 6 127.0.0.1 >nul
goto :curl_loop

:download_ps
echo [INFO] Downloading with PowerShell (this may take a few minutes)...
if exist "%WV2_TMP%" (
  echo [INFO] Note: PowerShell fallback restarts from the beginning.
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri $env:WV2_URL -OutFile $env:WV2_TMP"
if errorlevel 1 goto :fail_download

:verify
echo [INFO] Verifying installer size and Microsoft Authenticode signature...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; if (-not (Test-Path -LiteralPath $env:WV2_TMP)) { throw 'Downloaded file is missing.' }; $len=(Get-Item -LiteralPath $env:WV2_TMP).Length; if ($len -lt 52428800) { throw ('File is too small (' + $len + ' bytes). Expected full Evergreen Standalone x64 installer, not bootstrapper.') }; $sig=Get-AuthenticodeSignature -LiteralPath $env:WV2_TMP; if ($sig.Status -ne 'Valid') { throw ('Invalid digital signature status: ' + $sig.Status) }; if (-not $sig.SignerCertificate -or $sig.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { throw ('Unexpected signer: ' + ($sig.SignerCertificate.Subject)) }; Write-Host ('[OK] Verified Microsoft signature (' + [math]::Round($len / 1MB, 1) + ' MB).')"
if errorlevel 1 goto :fail_verify

move /y "%WV2_TMP%" "%WV2_OUT%" >nul
if errorlevel 1 goto :fail_move

echo [OK] Saved to %WV2_OUT%
goto :ok

:fail_download
echo.
echo [ERROR] Automatic download failed.
if exist "%WV2_TMP%" (
  echo [INFO] Partial file was kept at %WV2_TMP% so the next run can resume.
)
echo If this build PC is offline or behind a proxy, download it manually on an online PC:
echo   https://developer.microsoft.com/en-us/microsoft-edge/webview2/
echo Choose "Evergreen Standalone Installer" (x64), NOT the small online bootstrapper.
echo Rename it WebView2RuntimeInstallerX64.exe and place it in Printer\Packaging\.
goto :fail_exit

:fail_verify
if exist "%WV2_TMP%" del /f /q "%WV2_TMP%" >nul 2>nul
if "%FRESH_RETRIED%"=="0" (
  set "FRESH_RETRIED=1"
  set "TRY_NUM=0"
  echo [WARN] Verification failed ^(possibly stale/mixed partial file^). Retrying clean download once...
  where curl.exe >nul 2>nul
  if not errorlevel 1 goto :curl_loop
  goto :download_ps
)
echo.
echo [ERROR] Downloaded WebView2 file failed size or signature verification and was removed.
goto :fail_exit

:fail_move
echo.
echo [ERROR] Could not move verified file to %WV2_OUT%.
goto :fail_exit

:fail_exit
if "%NO_PAUSE%"=="0" pause
endlocal
exit /b 1

:ok
if "%NO_PAUSE%"=="0" pause
endlocal
exit /b 0
