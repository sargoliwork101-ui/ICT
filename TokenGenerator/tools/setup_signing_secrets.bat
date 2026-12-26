@echo off
chcp 65001 >nul
setlocal
rem ==========================================================================
rem  جنراتور کد — ساخت کلید امضای ثابت و گذاشتن آن در Secretهای گیت‌هاب
rem  فقط یک بار اجرا می‌شود. کلید روی همین سیستم ساخته می‌شود و داخل
rem  مخزن یا چت نمی‌رود. نیاز: keytool (JDK 17 یا Android Studio) و gh.
rem ==========================================================================
set "REPO=sargoliwork101-ui/ICT"
set "KEYDIR=%USERPROFILE%\ICT-signing"
set "KS=%KEYDIR%\ict-update.jks"
set "B64=%KEYDIR%\ict-update.b64"

where keytool >nul 2>nul || goto no_keytool
where gh >nul 2>nul || goto no_gh
gh auth status >nul 2>nul || goto no_gh_login

if not exist "%KEYDIR%" mkdir "%KEYDIR%"

if exist "%KS%" goto key_exists

echo.
echo === ۱) ساخت کلید امضا ===
echo رمز کلید (store password) و رمز کلیدِ alias را یادداشت کنید.
echo اگر این فایل را گم کنید، دیگر نمی‌توانید به‌روزرسانی بدهید.
keytool -genkeypair -v -keystore "%KS%" -alias ict -keyalg RSA -keysize 2048 -validity 10000
if errorlevel 1 goto fail
goto make_b64

:key_exists
echo.
echo فایل کلید از قبل وجود دارد: %KS%
echo (برای ساختنِ کلیدِ تازه، این فایل را دستی پاک کنید و دوباره اجرا کنید.)

:make_b64
echo.
echo === ۲) تبدیل کلید به base64 ===
powershell -NoProfile -Command "[IO.File]::WriteAllText('%B64%', [Convert]::ToBase64String([IO.File]::ReadAllBytes('%KS%')))"
if errorlevel 1 goto fail

echo.
echo === ۳) گذاشتن Secretها در گیت‌هاب ===
gh secret set ANDROID_KEYSTORE_BASE64 --repo %REPO% < "%B64%"
if errorlevel 1 goto fail
echo رمز store را همان‌جا که خواسته می‌شود وارد کنید:
gh secret set ANDROID_KEYSTORE_PASSWORD --repo %REPO%
if errorlevel 1 goto fail
gh secret set ANDROID_KEY_ALIAS --repo %REPO% --body ict
if errorlevel 1 goto fail
echo رمز کلیدِ alias را وارد کنید:
gh secret set ANDROID_KEY_PASSWORD --repo %REPO%
if errorlevel 1 goto fail
del "%B64%" >nul 2>nul

echo.
echo === ۴) انتشار نسخه ۱.۴.۳ ===
set "GO="
set /p "GO=Release token-v1.4.3 ساخته شود؟ (y/n): "
if /i "%GO%"=="y" (
  gh workflow run token-apk.yml --repo %REPO% -f publish_version=1.4.3
  if errorlevel 1 goto fail
  echo ورک‌فلو اجرا شد. بعد از سبز شدن، Release در صفحهٔ Releases مخزن ظاهر می‌شود.
) else (
  echo انتشار انجام نشد. بعداً می‌توانید از تب Actions اجرا کنید.
)

echo.
echo تمام شد. فایل کلید را جای امن پشتیبان بگیرید: %KS%
pause
exit /b 0

:no_keytool
echo keytool پیدا نشد. JDK 17 یا Android Studio نصب کنید.
pause
exit /b 1

:no_gh
echo gh (GitHub CLI) پیدا نشد. از https://cli.github.com نصب کنید.
pause
exit /b 1

:no_gh_login
echo gh وارد حساب نشده است. اول دستور gh auth login را اجرا کنید.
pause
exit /b 1

:fail
echo.
echo خطا رخ داد. پیام بالا را بخوانید؛ مراحل انجام‌شده دوباره امن است.
if exist "%B64%" del "%B64%" >nul 2>nul
pause
exit /b 1
