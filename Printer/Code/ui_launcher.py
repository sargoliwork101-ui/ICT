# -------------------------------------------------------------------
# Project: ICT Printer
# Module: راه‌انداز رابط تازهٔ دسکتاپ (WebView2) — پنجرهٔ بومی، بدون مرورگر و بدون سرور
# Version: 1.40.0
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
import main_bridge     # noqa: E402
import storage         # noqa: E402
import ui_bridge       # noqa: E402

UI_DIR = os.path.abspath(os.path.join(HERE, os.pardir, "ui"))
INDEX_PATH = os.path.join(UI_DIR, "index.html")
WINDOW_TITLE = "ICT Printer — چاپ و کاربران"


def _folder_dialog():
    """تابع انتخاب پوشهٔ بومی؛ به main_bridge تزریق می‌شود تا پل به webview وابسته نباشد.

    پنجره در لحظهٔ فراخوانی از `webview.windows` گرفته می‌شود؛ این‌طور لازم نیست
    اول پنجره ساخته شود و بعد پل — که در pywebview ترتیب اشتباهی است.
    """
    def pick():
        import webview
        window = webview.windows[0] if getattr(webview, "windows", None) else None
        if window is None:
            return None
        return window.create_file_dialog(webview.FOLDER_DIALOG)
    return pick


def create_bridges(current_user=None):
    """دو پل روی همان دیتابیس واقعی: پنجرهٔ اصلی (چاپ) + پنجرهٔ کاربران."""
    store = auth.UserStore(config.DB_PATH)
    history = storage.PrintHistory(config.DB_PATH)
    who = current_user if current_user is not None else os.environ.get("ICT_USER", "")
    user = store.get_user(who) if who else None
    users = ui_bridge.UsersBridge(store, current_user=who)
    main = main_bridge.MainBridge(
        history,
        username=(user or {}).get("username", who),
        role=(user or {}).get("role", "admin"),
        code=(user or {}).get("code", ""),
        permissions=(user or {}).get("permissions", []),
        folder_picker=_folder_dialog(),
    )
    return main, users, store


class DesktopApi:
    """یک شیء برای JavaScript — متدهای هر دو پنجره با پیشوند جدا می‌شوند.

    چرا یک کلاس؟ چون `js_api` در pywebview فقط متدهای یک شیء را در معرض می‌گذارد؛
    با این پوشش، `pywebview.api.print_test(...)` و `pywebview.api.snapshot()` هر دو
    کار می‌کنند و هیچ‌کدام از متدهای قبلی عوض نشده است.
    """

    def __init__(self, main, users, store=None):
        self._main = main
        self._users = users
        self._store = store

    # ------------------------------ پنجرهٔ اصلی (چاپ)
    def print_state(self):
        return self._main.state()

    def refresh_printers(self):
        return self._main.state()

    def choose_printer(self, name):
        return self._main.choose_printer(name)

    def pick_folder(self):
        return self._main.pick_folder()

    def set_folder(self, path):
        return self._main.set_folder(path)

    def open_folder(self):
        return self._main.open_folder()

    def save_templates(self, data=None):
        return self._main.save_templates(data)

    def print_test(self, kind):
        return self._main.print_test(kind)

    # ------------------------------ پنجرهٔ کاربران
    def snapshot(self):
        return self._users.snapshot()

    def list_users(self, query=""):
        return self._users.list_users(query)

    def role_defaults(self, role):
        return self._users.role_defaults(role)

    def create_user(self, data=None):
        return self._users.create_user(data)

    def update_user(self, data=None):
        return self._users.update_user(data)

    def change_password(self, data=None):
        return self._users.change_password(data)

    def delete_user(self, data=None):
        return self._users.delete_user(data)


def build_window(webview, current_user=None, api=None):
    """پنجرهٔ بومی را می‌سازد (از main جدا است تا بدون نمایشگر هم قابل تست باشد)."""
    if api is None:
        main, users, store = create_bridges(current_user)
        api = DesktopApi(main, users, store)
    return webview.create_window(
        WINDOW_TITLE,
        url=INDEX_PATH,
        js_api=api,
        width=1240, height=860, min_size=(1000, 660),
        background_color="#0b1120",
    )


def can_run():
    """آیا رابط تازه قابل اجراست؟ (برای انتخاب خودکار در Run.bat)"""
    if not os.path.isfile(INDEX_PATH):
        return False, "فایل رابط پیدا نشد."
    try:
        import webview  # noqa: F401
    except ImportError:
        return False, "pywebview نصب نیست."
    return True, ""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--probe" in argv:
        ok, reason = can_run()
        print("OK" if ok else "NO: " + reason)
        return 0 if ok else 1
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
