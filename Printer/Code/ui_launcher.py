# -------------------------------------------------------------------
# Project: ICT Printer
# Module: راه‌انداز رابط تازهٔ دسکتاپ (WebView2) — پنجرهٔ بومی، بدون مرورگر و بدون سرور
# Version: 1.38.0
# -------------------------------------------------------------------
"""پنجرهٔ «مدیریت کاربران» با رابط HTML/CSS داخل WebView2 ویندوز.

چرا این فایل جدا از `printer_app.py` است؟ چون اصلِ درخواست صاحب پروژه این بود:
«منطق برنامه خراب نشود». پس رابط تازه فعلاً **کنار** برنامهٔ فعلی است، نه جای آن:
- `printer_app.py` دست‌نخورده و همچنان پیش‌فرض کار می‌کند.
- این فایل فقط یک پنجرهٔ آزمایشی باز می‌کند که از **همان** دیتابیس و **همان**
  توابع منطقی (`auth`, `permissions`, `dedup`, `users_search`) استفاده می‌کند.

بدون مرورگر: `webview.create_window` یک پنجرهٔ بومی WebView2 می‌سازد و از
`webbrowser` هیچ استفاده‌ای نمی‌شود. بدون سرور: پل `js_api` مستقیم در حافظه است؛
هیچ پورتی باز نمی‌شود (برای همین هیچ هشدار فایروالی هم ندارد).

اجرا (ویندوز):
    pip install pywebview
    python Printer\\Code\\ui_launcher.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import auth            # noqa: E402
import config          # noqa: E402
import ui_bridge       # noqa: E402

UI_DIR = os.path.abspath(os.path.join(HERE, os.pardir, "ui"))
INDEX_PATH = os.path.join(UI_DIR, "index.html")
WINDOW_TITLE = "ICT Printer — مدیریت کاربران"


def create_bridge(current_user=None):
    """پل را روی دیتابیس واقعی برنامه می‌سازد (همان فایلی که Tk استفاده می‌کند)."""
    store = auth.UserStore(config.DB_PATH)
    return ui_bridge.UsersBridge(store, current_user=current_user or os.environ.get("ICT_USER", ""))


def build_window(webview, current_user=None, bridge=None):
    """پنجرهٔ بومی را می‌سازد (از main جدا است تا بدون نمایشگر هم قابل تست باشد)."""
    return webview.create_window(
        WINDOW_TITLE,
        url=INDEX_PATH,
        js_api=bridge or create_bridge(current_user),
        width=1180, height=840, min_size=(980, 640),
        background_color="#0b1120",
    )


def main():
    if not os.path.isfile(INDEX_PATH):
        print("فایل رابط پیدا نشد:", INDEX_PATH)
        return 2
    try:
        import webview
    except ImportError:
        print("برای این رابط تازه، فقط یک‌بار این را نصب کنید:")
        print("    pip install pywebview")
        print("(برنامهٔ فعلی با Tk بدون این هم کار می‌کند؛ این فقط پنجرهٔ آزمایشی است.)")
        return 3
    if sys.platform != "win32":
        print("این پنجره برای WebView2 ویندوز ساخته شده است؛ روی این سیستم تست نشد.")
    build_window(webview)
    # روی ویندوز صریحاً موتور Edge/WebView2 را می‌خواهیم؛ نه MSHTML قدیمی و نه مرورگر.
    kwargs = {"gui": "edgechromium"} if sys.platform == "win32" else {}
    webview.start(**kwargs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
