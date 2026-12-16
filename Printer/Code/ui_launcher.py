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
ICON_PATH = os.path.join(_BUNDLE, "Assets", "ICTPrinter.ico")
if not os.path.isfile(ICON_PATH):
    ICON_PATH = getattr(config, "ICON_PATH", ICON_PATH)
APP_USER_MODEL_ID = "ICT.Printer.App"
WINDOW_TITLE = "ICT Printer — چاپ خودکار نتیجهٔ تست ICT"
_ICON_REFS = []


def _find_window_hwnd(title=WINDOW_TITLE):
    """یافتن HWND پنجرهٔ اصلی برنامه از روی عنوان پنجره (فقط ویندوز)."""
    if os.name != "nt":
        return 0
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    found = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    def visit(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if buf.value == title:
            found.append(hwnd)
            return False
        return True

    callback = enum_proc(visit)
    user32.EnumWindows(callback, 0)
    return found[0] if found else 0


def _set_windows_app_id(app_id=APP_USER_MODEL_ID):
    """جداسازی پنجره از آیکون پیش‌فرض python.exe در نوار وظیفهٔ ویندوز."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id))
        return True
    except Exception:
        logger.debug("SetCurrentProcessExplicitAppUserModelID failed", exc_info=True)
        return False


def _apply_native_window_icon(window, icon_path=None):
    """گذاشتن آیکون برنامه روی نوار عنوان، Alt+Tab و نوار وظیفهٔ پنجرهٔ WebView2."""
    path = icon_path or ICON_PATH
    if os.name != "nt" or not path or not os.path.isfile(path):
        return False
    applied = False
    hwnd = 0
    native = getattr(window, "native", None) if window is not None else None
    if native is not None:
        try:
            def _assign_winforms_icon():
                import clr
                clr.AddReference("System.Drawing")
                from System.Drawing import Icon as WinFormsIcon
                icon_obj = WinFormsIcon(path)
                native.Icon = icon_obj
                try:
                    native.ShowIcon = True
                except Exception:
                    pass
                _ICON_REFS.append(icon_obj)

            if getattr(native, "InvokeRequired", False):
                from System import Action
                native.Invoke(Action(_assign_winforms_icon))
            else:
                _assign_winforms_icon()
            applied = True
        except Exception:
            logger.debug("WinForms icon assignment failed", exc_info=True)
        try:
            handle = getattr(native, "Handle", None)
            if handle is not None:
                hwnd = int(handle.ToInt64())
        except Exception:
            hwnd = 0

    if not hwnd:
        hwnd = _find_window_hwnd(getattr(window, "title", None) or WINDOW_TITLE)
    if hwnd:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.GetSystemMetrics.argtypes = [ctypes.c_int]
            user32.GetSystemMetrics.restype = ctypes.c_int
            user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                          ctypes.c_int, ctypes.c_int, wintypes.UINT]
            user32.LoadImageW.restype = wintypes.HANDLE
            user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                            wintypes.WPARAM, wintypes.LPARAM]
            user32.SendMessageW.restype = wintypes.LPARAM

            image_icon = 1
            lr_loadfromfile = 0x0010
            wm_seticon = 0x0080
            icon_small, icon_big = 0, 1
            sm_w = user32.GetSystemMetrics(49) or 16   # SM_CXSMICON
            sm_h = user32.GetSystemMetrics(50) or 16   # SM_CYSMICON
            bg_w = user32.GetSystemMetrics(11) or 32   # SM_CXICON
            bg_h = user32.GetSystemMetrics(12) or 32   # SM_CYICON
            h_small = user32.LoadImageW(None, path, image_icon, sm_w, sm_h, lr_loadfromfile)
            h_big = user32.LoadImageW(None, path, image_icon, bg_w, bg_h, lr_loadfromfile)
            if h_small:
                user32.SendMessageW(hwnd, wm_seticon, icon_small, h_small)
                _ICON_REFS.append(h_small)
                applied = True
            if h_big:
                user32.SendMessageW(hwnd, wm_seticon, icon_big, h_big)
                _ICON_REFS.append(h_big)
                applied = True
            set_class = (getattr(user32, "SetClassLongPtrW", None)
                         if ctypes.sizeof(ctypes.c_void_p) == 8
                         else getattr(user32, "SetClassLongW", None))
            if set_class is not None:
                set_class.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
                set_class.restype = ctypes.c_ssize_t
                if h_big:
                    set_class(hwnd, -14, h_big)    # GCLP_HICON
                if h_small:
                    set_class(hwnd, -34, h_small)  # GCLP_HICONSM
        except Exception:
            logger.debug("Win32 WM_SETICON failed", exc_info=True)
    return applied


def _set_native_window_topmost(visible):
    """بالاآوردن پنجرهٔ بومی WebView2 روی پنجره‌های ویندوز برای مودال تأیید.

    z-index در CSS فقط داخل WebView اثر دارد؛ این مسیر مستقیماً HWND اصلی را
    TOPMOST می‌کند و پس از بستن آخرین مودال، وضعیت عادی پنجره را برمی‌گرداند.
    """
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    hwnd = _find_window_hwnd(WINDOW_TITLE)
    if not hwnd:
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    flags = 0x0002 | 0x0001 | 0x0040  # NOMOVE | NOSIZE | SHOWWINDOW
    if visible:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE اگر کوچک شده باشد
        insert_after = wintypes.HWND(-1)  # HWND_TOPMOST
    else:
        insert_after = wintypes.HWND(-2)  # HWND_NOTOPMOST
    ok = bool(user32.SetWindowPos(hwnd, insert_after, 0, 0, 0, 0, flags))
    if visible:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    return ok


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
    if hasattr(api, "_duplicate_window_topmost"):
        api._duplicate_window_topmost = _set_native_window_topmost
    try:
        icon_state = {"done": False}

        def _sync_icon(*_args, **_kwargs):
            if icon_state["done"]:
                return
            if _apply_native_window_icon(window):
                icon_state["done"] = True

        window.events.shown += _sync_icon
        window.events.loaded += _sync_icon
    except Exception:
        logger.debug("binding window icon events failed", exc_info=True)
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
        import inspect
        fonts.register_fonts()
        _set_windows_app_id()
        if sys.platform == "win32":
            import clr  # noqa: F401  (اگر pythonnet/clr خطایی داشت، خطای واقعی نمایش داده شود)
        build_window(webview, api=create_api(login_required="--no-login" not in argv))
        # روی ویندوز صریحاً موتور Edge/WebView2 را می‌خواهیم؛ نه MSHTML قدیمی و نه مرورگر.
        kwargs = {"gui": "edgechromium"} if sys.platform == "win32" else {}
        if os.path.isfile(ICON_PATH):
            try:
                if "icon" in inspect.signature(webview.start).parameters:
                    kwargs["icon"] = ICON_PATH
            except (TypeError, ValueError):
                pass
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
