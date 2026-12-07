#!/usr/bin/env python3
"""
اسکریپت جامع آفلاین‌سازی و اصلاح مسیرهای استاتیک
- اصلاح index.html و compare.html
- جایگزینی نسخه AG Grid با نسخه ۳۲
- تنظیم مسیرهای استاندارد /static/offline-assets
"""

import re
import shutil
from pathlib import Path
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
OFFLINE_ASSETS = STATIC_DIR / "offline-assets"

# اطمینان از وجود پوشه
OFFLINE_ASSETS.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------
# ۱. دانلود AG Grid نسخه ۳۲ (در صورت نیاز)
# ------------------------------------------------------------
AG_FILES = {
    "ag-grid-community.min.js": "https://cdn.jsdelivr.net/npm/ag-grid-community@32.2.1/dist/ag-grid-community.min.js",
    "ag-grid.min.css": "https://cdn.jsdelivr.net/npm/ag-grid-community@32.2.1/styles/ag-grid.min.css",
    "ag-theme-alpine.min.css": "https://cdn.jsdelivr.net/npm/ag-grid-community@32.2.1/styles/ag-theme-alpine.min.css",
}

def download_ag_grid():
    print("📥 بررسی فایل‌های AG Grid نسخه ۳۲...")
    for filename, url in AG_FILES.items():
        dest = OFFLINE_ASSETS / filename
        if not dest.exists():
            print(f"  دانلود {filename} ...")
            r = requests.get(url, verify=False)
            r.raise_for_status()
            dest.write_bytes(r.content)
        else:
            print(f"  ✓ {filename} موجود است.")
    # حذف نسخه‌های قدیمی v32 جداگانه اگر وجود دارند
    for old in OFFLINE_ASSETS.glob("*v32*"):
        old.unlink()
        print(f"  حذف فایل قدیمی: {old.name}")

# ------------------------------------------------------------
# ۲. اصلاح فایل‌های HTML
# ------------------------------------------------------------
def fix_html(filepath: Path):
    print(f"\n🔧 اصلاح {filepath.relative_to(BASE_DIR)}")
    content = filepath.read_text(encoding="utf-8")

    # حذف لینک‌های CDN گوگل فونت و فونت آسوم
    content = re.sub(
        r'<link[^>]*fonts\.googleapis\.com[^>]*>',
        '',
        content
    )
    content = re.sub(
        r'<link[^>]*cdnjs\.cloudflare\.com[^>]*font-awesome[^>]*>',
        '',
        content
    )
    # حذف لینک‌های تکراری offline-assets با مسیر ناقص
    # ابتدا مسیرهای ناقص را اصلاح می‌کنیم
    content = content.replace('href="offline-assets/', 'href="/static/offline-assets/')
    content = content.replace('src="offline-assets/', 'src="/static/offline-assets/')
    content = content.replace('href="static/offline-assets/', 'href="/static/offline-assets/')
    content = content.replace('src="static/offline-assets/', 'src="/static/offline-assets/')

    # حذف لینک‌های تکراری offline-assets
    lines = content.splitlines()
    new_lines = []
    seen_assets = set()
    for line in lines:
        if "/static/offline-assets/" in line:
            # استخراج نام فایل از لینک
            match = re.search(r'/([^/]+\.(?:css|js))', line)
            if match:
                asset_name = match.group(1)
                if asset_name in seen_assets:
                    continue  # تکراری است
                seen_assets.add(asset_name)
        new_lines.append(line)
    content = "\n".join(new_lines)

    # اطمینان از وجود لینک‌های ضروری در head
    required_links = [
        '<link rel="stylesheet" href="/static/offline-assets/fonts/vazirmatn/vazirmatn.css">',
        '<link rel="stylesheet" href="/static/offline-assets/font-awesome/css/all.min.css">',
        '<link rel="stylesheet" href="/static/offline-assets/ag-grid.min.css">',
        '<link rel="stylesheet" href="/static/offline-assets/ag-theme-alpine.min.css">',
        '<script src="/static/offline-assets/ag-grid-community.min.js"></script>',
        '<script src="/static/offline-assets/chart.min.js"></script>',
        '<script src="/static/offline-assets/chartjs-plugin-datalabels.min.js"></script>',
    ]
    head_end = "</head>"
    for link in required_links:
        if link not in content:
            content = content.replace(head_end, f"    {link}\n{head_end}")

    filepath.write_text(content, encoding="utf-8")
    print("  ✅ اصلاح شد.")

# ------------------------------------------------------------
# ۳. بررسی و اصلاح فایل‌های JS (افزودن theme: "legacy")
# ------------------------------------------------------------
def fix_js_files():
    js_files = list((STATIC_DIR / "js").glob("*.js"))
    for js_file in js_files:
        if js_file.name not in ["main.js", "optimizer.js"]:
            continue
        print(f"\n🔍 بررسی {js_file.name}")
        content = js_file.read_text(encoding="utf-8")
        if "theme: 'legacy'" in content or 'theme: "legacy"' in content:
            print("  ✓ theme: 'legacy' از قبل وجود دارد.")
            continue
        # الگوهای gridOptions
        patterns = [
            (r"(const\s+gridOptions\s*=\s*\{)", r"\1\n    theme: 'legacy',"),
            (r"(agGrid\.createGrid\s*\(\s*document\.getElementById\([^)]+\)\s*,\s*\{)", r"\1\n        theme: 'legacy',"),
            (r"(agGrid\.createGrid\s*\(\s*[^,]+,\s*\{)(\s*\.\.\.commonOpts,?)", r"\1\n        theme: 'legacy',\2"),
        ]
        new_content = content
        for pat, rep in patterns:
            new_content = re.sub(pat, rep, new_content)
        if new_content != content:
            # پشتیبان
            backup = js_file.with_suffix(".js.bak")
            shutil.copy(js_file, backup)
            js_file.write_text(new_content, encoding="utf-8")
            print(f"  ✅ theme: 'legacy' اضافه شد. پشتیبان: {backup.name}")
        else:
            print("  ℹ️ الگوی gridOptions یافت نشد.")

# ------------------------------------------------------------
# اجرای اصلی
# ------------------------------------------------------------
def main():
    print("🚀 شروع فرآیند اصلاح خودکار...")
    download_ag_grid()
    fix_html(TEMPLATES_DIR / "index.html")
    compare_html = TEMPLATES_DIR / "compare.html"
    if compare_html.exists():
        fix_html(compare_html)
    fix_js_files()
    print("\n✅ تمام مراحل با موفقیت انجام شد.")
    print("⚠️  نکته: پس از اجرای برنامه، کش مرورگر خود را کاملاً پاک کنید.")
    print("   دستور: Ctrl+Shift+Del → All time → Cached images/files")

if __name__ == "__main__":
    main()