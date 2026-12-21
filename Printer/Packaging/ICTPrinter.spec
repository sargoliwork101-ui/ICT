# -*- mode: python ; coding: utf-8 -*-
# -------------------------------------------------------------------
# Project: ICT Printer
# Module: فایل ساخت exe با PyInstaller (نسخهٔ ۱.۴۸.۰)
# Version: 1.48.0
# -------------------------------------------------------------------
"""ساخت «ICTPrinter.exe» — تک‌فایل با آیکون و رابط وب.

اجرا از ریشهٔ پوشهٔ Printer:
    pyinstaller --noconfirm --clean Packaging/ICTPrinter.spec

یا ساده‌تر: روی `Build-Exe.bat` دوبار کلیک کنید (خودش PyInstaller را نصب و
همین فایل را اجرا می‌کند).

چه چیزی بسته‌بندی می‌شود؟
  - نقطهٔ شروع: `Code/ui_launcher.py` (رابط تازهٔ WebView2)
  - `ui/` (HTML/CSS/JS رابط) و `Assets/` (فونت وزیرمتن + آیکون) به‌صورت داده
  - ماژول‌های ویندوزی چاپ (`win32print`, `win32ui`) به‌عنوان hidden import
  - بدون کنسول سیاه (`console=False`) و با آیکون `Assets/ICTPrinter.ico`

خروجی: `dist/ICTPrinter.exe` — فایل اجرایی تک‌فایل است.
"""
import os

HERE = os.path.dirname(os.path.abspath(SPECPATH))  # پوشهٔ Printer/ (یک سطح بالاتر از Packaging/)
CODE = os.path.join(HERE, "Code")
UI = os.path.join(HERE, "ui")
ASSETS = os.path.join(HERE, "Assets")
ICON = os.path.join(ASSETS, "ICTPrinter.ico")

# ماژول‌هایی که PyInstaller از روی import پیدا نمی‌کند (بارگذاری در زمان اجرا)
HIDDEN = [
    "webview", "webview.platforms.winforms", "webview.platforms.edgechromium", "clr",            # پنجرهٔ WebView2
    "win32print", "win32ui", "win32con", "win32api", "pywintypes",
    "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageWin",                                        # آیکون/تصویر ویندوز
    "segno",                                                   # تولید QR Code
    "pymysql",                                                 # اتصال دیتابیس سرور (۱.۶۶.۵۵)
]

# چیزهایی که هیچ‌وقت لازم نمی‌شوند و حجم exe را چند برابر می‌کنند
EXCLUDES = ["matplotlib", "numpy", "pandas", "scipy", "pytest", "IPython",
            "notebook", "PyQt5", "PySide2", "PySide6", "tkinter.test"]

a = Analysis(
    [os.path.join(CODE, "ui_launcher.py")],
    pathex=[CODE],
    binaries=[],
    datas=[(UI, "ui"), (ASSETS, "Assets")],
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ICTPrinter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # بدون پنجرهٔ سیاه خط فرمان
    disable_windowed_traceback=False,
    icon=ICON if os.path.isfile(ICON) else None,
)
