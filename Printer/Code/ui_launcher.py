# -------------------------------------------------------------------
# Project: ICT Printer
# Module: راه‌انداز رابط تازهٔ دسکتاپ (WebView2) — پنجرهٔ بومی، بدون مرورگر و بدون سرور
# Version: 1.48.0
# -------------------------------------------------------------------
"""پنجرهٔ اصلی برنامه با رابط HTML/CSS داخل WebView2 ویندوز.

بدون مرورگر: `webview.create_window` یک پنجرهٔ بومی WebView2 می‌سازد. بدون سرور:
پل `js_api` مستقیم در حافظه است؛ هیچ پورتی باز نمی‌شود (پس هیچ هشدار فایروالی هم
ندارد). منطق برنامه دست‌نخورده است: همهٔ کارها در `desktop_api.DesktopApi` و پل‌های
خالص آن انجام می‌شود (`auth`, `storage`, `printing`, `app_core`, `backup`, …).

اجرا (ویندوز):
    pip install pywebview
    python Printer\\Code\\ui_launcher.py            # با صفحهٔ ورود
    python Printer\\Code\\ui_launcher.py --no-login # بدون ورود (مثل LOGIN_REQUIRED=False)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import config                      # noqa: E402
import fonts                       # noqa: E402
from desktop_api import DesktopApi  # noqa: E402,F401  (همان کلاس؛ برای سازگاری دوباره صادر می‌شود)

import logging

logger = logging.getLogger(__name__)

def _find_bundle_dir():
    """ریشهٔ داده‌ها (`ui/`, `Assets/`) در هر سه حالت: PyInstaller، Nuitka و اجرای مستقیم."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(meipass)
    candidates.append(HERE)                                          # Nuitka standalone / onefile
    candidates.append(os.path.dirname(os.path.abspath(sys.executable)))
    candidates.append(os.path.abspath(os.path.join(HERE, os.pardir)))  # اجرای مستقیم از Code/
    for base in candidates:
        if base and os.path.isfile(os.path.join(base, "ui", "index.html")):
            return os.path.abspath(base)
    return os.path.abspath(os.path.join(HERE, os.pardir))


# ۱.۵۵.۲: سازگار با PyInstaller (`_MEIPASS`)، Nuitka (`HERE`) و اجرای مستقیم (`../`)
_BUNDLE = _find_bundle_dir()
UI_DIR = os.path.abspath(os.path.join(_BUNDLE, "ui"))
INDEX_PATH = os.path.join(UI_DIR, "index.html")
WINDOW_TITLE = "ICT Printer — چاپ خودکار نتیجهٔ تست ICT"


def _first(result):
    """خروجی دیالوگ‌های pywebview گاهی تاپل است و گاهی رشته."""
    if isinstance(result, (list, tuple)):
        return result[0] if result else None
    return result


def _dialog_kind(webview, name):
    """نوع دیالوگ: در pywebview 6 با `FileDialog.OPEN/FOLDER/SAVE` و در 4.x با ثابت‌های قدیمی."""
    enum = getattr(webview, "FileDialog", None)
    if enum is not None:
        return getattr(enum, name)
    return getattr(webview, name + "_DIALOG")


def _file_types(extension):
    """فیلتر فایل به قالبی که pywebview می‌پذیرد: «توضیح (*.پسوند)».

    pywebview هر رشتهٔ دیگری (مثل «*.csv») را با ValueError رد می‌کند و دیالوگ اصلاً باز نمی‌شود.
    """
    return (f"ICT Printer (*{extension})",) if extension else ()


def _window():
    import webview
    windows = getattr(webview, "windows", None)
    return windows[0] if windows else None


def _folder_dialog():
    """انتخاب پوشهٔ بومی؛ به پل تزریق می‌شود تا خودِ پل به webview وابسته نباشد."""
    def pick():
        import webview
        window = _window()
        if window is None:
            return None
        return _first(window.create_file_dialog(_dialog_kind(webview, "FOLDER")))
    return pick


def _save_dialog():
    """دیالوگ «ذخیره به نام» بومی (پشتیبان و خروجی CSV)."""
    def pick(default_name="", extension="", directory=""):
        import webview
        window = _window()
        if window is None:
            return None
        path = _first(window.create_file_dialog(_dialog_kind(webview, "SAVE"), directory=directory or "",
                                                save_filename=default_name or "",
                                                file_types=_file_types(extension)))
        if path and extension and not str(path).lower().endswith(extension.lower()):
            path = f"{path}{extension}"
        return path
    return pick


def _open_dialog():
    """دیالوگ «انتخاب فایل» بومی (بازگردانی پشتیبان)."""
    def pick(extension="", directory=""):
        import webview
        window = _window()
        if window is None:
            return None
        return _first(window.create_file_dialog(_dialog_kind(webview, "OPEN"), directory=directory or "",
                                                file_types=_file_types(extension)))
    return pick


def create_api(login_required=None):
    """API یکپارچه روی دیتابیس واقعی برنامه (`config.DB_PATH`)."""
    return DesktopApi(
        db_path=config.DB_PATH,
        folder_picker=_folder_dialog(),
        save_picker=_save_dialog(),
        open_picker=_open_dialog(),
        login_required=login_required,
    )


def build_window(webview, api=None):
    """پنجرهٔ بومی را می‌سازد (از main جدا است تا بدون نمایشگر هم قابل تست باشد)."""
    if api is None:
        api = create_api()
    window = webview.create_window(
        WINDOW_TITLE,
        url=INDEX_PATH,
        js_api=api,
        width=1240, height=860, min_size=(1000, 660),
        background_color="#0b1120",
    )
    try:
        # بستن پنجره = توقف پایش و ثبت خروج (مثل بستن پنجرهٔ Tk)
        window.events.closed += api.shutdown
    except Exception:
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
    return window


def can_run():
    """آیا رابط تازه قابل اجراست؟ (برای انتخاب خودکار در Run.bat)"""
    if not os.path.isfile(INDEX_PATH):
        return False, "فایل رابط پیدا نشد."
    try:
        import webview  # noqa: F401
    except ImportError:
        return False, "pywebview نصب نیست."
    return True, ""


def _report_startup_error(title, detail):
    """ثبت و نمایش خطای راه‌اندازی (در نسخهٔ exe بدون کنسول، کاربر خطا را ببیند)."""
    import logging
    logging.getLogger(__name__).info("%s — %s", title, detail)  # A13: به‌جای print
    try:
        log_dir = os.path.dirname(config.DB_PATH)
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "startup_error.log"), "a", encoding="utf-8") as fh:
            fh.write(f"=== {title} ===\n{detail}\n\n")
    except Exception:
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
    if sys.platform == "win32" and "--probe" not in sys.argv:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, str(detail), str(title), 0x10)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--probe" in argv:
        ok, reason = can_run()
        print("OK" if ok else "NO: " + reason)
        return 0 if ok else 1
    if not os.path.isfile(INDEX_PATH):
        _report_startup_error("ICT Printer — خطای راه‌اندازی",
                              f"فایل رابط پیدا نشد:\n{INDEX_PATH}\n(_BUNDLE={_BUNDLE})")
        return 2
    try:
        import webview
    except ImportError as exc:
        _report_startup_error("ICT Printer — خطای راه‌اندازی",
                              f"کتابخانهٔ pywebview پیدا نشد:\n{exc}")
        return 3
    if sys.platform != "win32":
        print("این پنجره برای WebView2 ویندوز ساخته شده است؛ روی این سیستم تست نشد.")
    try:
        fonts.register_fonts()
        if sys.platform == "win32":
            import clr  # noqa: F401  (اگر pythonnet/clr خطایی داشت، خطای واقعی نمایش داده شود)
        build_window(webview, api=create_api(login_required="--no-login" not in argv))
        # روی ویندوز صریحاً موتور Edge/WebView2 را می‌خواهیم؛ نه MSHTML قدیمی و نه مرورگر.
        kwargs = {"gui": "edgechromium"} if sys.platform == "win32" else {}
        webview.start(**kwargs)
    except Exception as exc:
        import traceback
        _report_startup_error("ICT Printer — پنجره باز نشد",
                              f"{exc}\n\n{traceback.format_exc()}")
        return 1
    finally:
        fonts.unregister_fonts()
    return 0


if __name__ == "__main__":
    import applog
    applog.setup()   # لاگ فایلی (A13) — قبل از شروع برنامه
    sys.exit(main())
