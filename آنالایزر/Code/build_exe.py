# -------------------------------------------------------------------
# Project: ICT Analyzer Pro Builder
# Description: Automates the PyInstaller build process (Path Fixed, Icon Support & Auto-Dependency Install)
# -------------------------------------------------------------------
import PyInstaller.__main__
import os
import shutil
import sys
import subprocess

# نام برنامه خروجی
APP_NAME = "ICT Analyzer Pro"
# نام فایل آیکون (باید کنار همین فایل باشد)
ICON_FILE = "app_icon.ico"

def install_package(package_name):
    """نصب پکیج با استفاده از pip"""
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])
    except subprocess.CalledProcessError:
        print(f"❌ Failed to install {package_name}. Please install manually.")

def build():
    # 1. تثبیت مسیر اجرا: رفتن به پوشه‌ای که این اسکریپت در آن قرار دارد
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)
    print(f"--- Working Directory set to: {script_dir} ---")
    print(f"--- Starting Build Process for {APP_NAME} ---")

    # 2. حذف پوشه‌های بیلد قبلی برای تمیزکاری
    if os.path.exists('build'): 
        try: shutil.rmtree('build')
        except Exception: pass
    if os.path.exists('dist'): 
        try: shutil.rmtree('dist')
        except Exception: pass

    # 3. تنظیم آرگومان‌های PyInstaller
    args = [
        'app.py',
        f'--name={APP_NAME}',
        '--noconfirm',
        '--onedir', 
        '--windowed',
        '--add-data=templates;templates',
        '--add-data=static;static',
        '--clean',
    ]

    # 4. بررسی وجود آیکون و اضافه کردن آن
    if os.path.exists(ICON_FILE):
        print(f"✅ Icon file found: {ICON_FILE}")
        args.append(f'--icon={ICON_FILE}')
    else:
        print(f"⚠️ Icon file '{ICON_FILE}' not found. Building with default icon.")
        print("   (To add an icon, place 'app_icon.ico' in the 'Code' folder)")

    # 5. اجرای دستور ساخت
    try:
        PyInstaller.__main__.run(args)
        
        print("\n" + "="*50)
        print("--- Build Complete! ---")
        print(f"Output location: {os.path.join(script_dir, 'dist', APP_NAME)}")
        print("="*50)
        
    except Exception as e:
        print("\n❌ Build Failed!")
        print(f"Error: {e}")

if __name__ == '__main__':
    # بررسی و نصب پیش‌نیازها
    print("--- Checking dependencies ---")
    
    # 1. نصب PyInstaller
    try:
        import PyInstaller
    except ImportError:
        print("Installing PyInstaller...")
        install_package("pyinstaller")

    # 2. نصب Pillow (حیاتی برای پردازش آیکون) — فقط بررسی وجود، بدون ایمپورت جانبی
    import importlib.util
    if importlib.util.find_spec("PIL") is None:
        print("Installing Pillow (Required for icon processing)...")
        install_package("Pillow")
    
    build()