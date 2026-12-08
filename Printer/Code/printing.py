# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط چاپ ویندوز (win32print/GDI) — آفلاین؛ فقط روی ویندوز با pywin32
# Version: 1.20.0
# -------------------------------------------------------------------
# نکته: این ماژول روی سیستم‌های غیر ویندوزی هم import می‌شود (تست‌ها آنلایمنت مسیر چاپ واقعی را لمس نمی‌کنند).

PAGE_MARGIN_PX = 48
FONT_HEIGHT_PX = 34
LINE_SPACING_PX = 12
PRINT_DPI = 203          # تفکیک رایج لیبل‌پرینترهای حرارتی (۸ نقطه بر میلی‌متر)
PX_PER_MM = PRINT_DPI / 25.4

import datetime
import os
import sys
import traceback

try:
    import fonts as _fonts_mod
    PRINT_FONT = _fonts_mod.UI_FONT
except Exception:
    PRINT_FONT = "Vazirmatn"


def debug_log_path():
    """مسیر فایل لاگ دیباگ چاپ (%APPDATA%\\ICTPrinter\\print_debug.log)."""
    try:
        import config
        base = config.APP_DATA_DIR
    except Exception:
        base = os.path.expanduser("~")
    return os.path.join(base, "print_debug.log")


def debug_log(message):
    """ثبت غیرمسدودکنندهٔ قدم‌های چاپ در فایل؛ هرگز استثنا پرتاب نمی‌کند."""
    try:
        path = debug_log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} | {message}\n")
    except Exception:
        pass


def _load_win32():
    import win32print  # pywin32 — فقط ویندوز
    import win32ui
    import win32con
    return win32print, win32ui, win32con


def list_windows_printers():
    """لیست پرینترهای محلی و شبکهٔ متصل به ویندوز؛ خروجی فقط نام‌ها (لیست خالی روی سیستم غیر ویندوزی)."""
    try:
        win32print, _, _ = _load_win32()
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        printers = win32print.EnumPrinters(flags, None, 2)
        return sorted({p["pPrinterName"] for p in printers})
    except Exception:
        return []


# -------------------------------------------------------------------
# خلاصهٔ تنظیمات درایور (DEVMODE) و فرم‌ها — ریاضی/فرمت خالص برای تست
# -------------------------------------------------------------------
# GetDeviceCaps indexهای مربوط به ابعاد فیزیکی/ناحیهٔ چاپی
LOGPIXELSX, LOGPIXELSY = 88, 90
PHYSICALWIDTH, PHYSICALHEIGHT = 110, 111
PHYSICALOFFSETX, PHYSICALOFFSETY = 112, 113

_DM_FIELDS = [
    # (کلید DEVMODE, برچسب فارسی, نحوهٔ نمایش)
    ("FormName", "فرم پیش‌فرض", "str"),
    ("PaperSize", "کد اندازهٔ کاغذ (PaperSize)", "str"),
    ("PaperWidth", "عرض کاغذ", "tenth_mm"),
    ("PaperHeight", "ارتفاع کاغذ", "tenth_mm"),
    ("Orientation", "جهت (1=عمودی، 2=افقی)", "str"),
    ("PrintQuality", "کیفیت چاپ", "str"),
    ("YResolution", "تفکیک عمودی (dpi)", "str"),
    ("Color", "رنگ", "str"),
    ("Duplex", "چاپرس دوطرفه", "str"),
    ("Copies", "تعداد نسخه", "str"),
    ("MediaType", "نوع رسانه (MediaType)", "str"),
    ("DefaultSource", "منبع/سینی پیش‌فرض", "str"),
    ("TTOption", "فونت‌های TrueType (TTOption)", "str"),
]


def summarize_devmode(dm):
    """دیکشنری DEVMODE را به فهرست (برچسب فارسی، مقدار نمایشی) تبدیل می‌کند.
    فیلدهای دودویی/حجیم (مثل DriverData) نادیده گرفته می‌شوند؛ ورودی None → []."""
    if not isinstance(dm, dict):
        return []
    rows = []
    for key, label, kind in _DM_FIELDS:
        value = dm.get(key)
        if value is None or value == "":
            continue
        if kind == "tenth_mm":
            try:
                v = float(value)
                if v <= 0:
                    continue
                rows.append((label, f"{v:.0f} ({v / 10:.1f} میلی‌متر)"))
            except (TypeError, ValueError):
                rows.append((label, str(value)))
        else:
            rows.append((label, str(value)))
    return rows


def format_forms(forms):
    """خروجی EnumForms ویندوز را به ردیف‌های نمایشی تبدیل می‌کند: «نام — W×H میلی‌متر»."""
    rows = []
    for form in forms or []:
        try:
            name = str(form.get("pName") or form.get("pNameW") or "?")
        except AttributeError:
            name = "?"
        size = None
        try:
            size = form.get("Size")
        except AttributeError:
            size = None
        dims = ""
        if size:
            try:
                w, h = int(size[0]) / 1000.0, int(size[1]) / 1000.0
                dims = f" — {w:.0f}×{h:.0f} میلی‌متر"
            except (TypeError, ValueError, IndexError):
                dims = ""
        rows.append(f"{name}{dims}")
    return rows


# -------------------------------------------------------------------
# تنظیم اندازهٔ کاغذ/برچسب درایور (DEVMODE کاربر) — منطقی خالص + گلوگاه ویندوز
# -------------------------------------------------------------------
DMPAPER_USER = 256               # کاغذ سفارشی
DM_PAPERSIZE, DM_PAPERLENGTH, DM_PAPERWIDTH = 0x00000002, 0x00000004, 0x00000008


def build_user_devmode(info, width_mm, height_mm):
    """کپیِ DEVMODE با اندازهٔ سفارشی (PaperSize=DMPAPER_USER، عرض/ارتفاع به دهم میلی‌متر) برمی‌گرداند.

    ورودی: دیکشنری DEVMODE موجود (از GetPrinter). خروجی: دیکشنری جدید؛ ورودی تغییر نمی‌کند.
    عرض/ارتفاع خارج از بازهٔ ۵..۳۰۰ میلی‌متر → ValueError.
    """
    try:
        w = float(width_mm)
        h = float(height_mm)
    except (TypeError, ValueError):
        raise ValueError("اندازهٔ لیبل باید عدد باشد (مثلاً ۴۰ و ۳۰)")
    if not (5 <= w <= 300 and 5 <= h <= 300):
        raise ValueError("اندازهٔ لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
    dm = dict(info)
    dm["PaperSize"] = DMPAPER_USER
    dm["PaperWidth"] = int(round(w * 10))
    dm["PaperHeight"] = int(round(h * 10))
    try:
        dm["Fields"] = int(dm.get("Fields", 0) or 0) | DM_PAPERSIZE | DM_PAPERLENGTH | DM_PAPERWIDTH
    except (TypeError, ValueError):
        dm["Fields"] = DM_PAPERSIZE | DM_PAPERLENGTH | DM_PAPERWIDTH
    return dm


def get_default_printer():
    try:
        win32print, _, _ = _load_win32()
        return win32print.GetDefaultPrinter()
    except Exception:
        return ""


def parse_font_px(text):
    """متن کاربر را به اندازهٔ فونت چاپ (پیکسل) تبدیل می‌کند؛ بازه ۶ تا ۱۲۰. در خطا ValueError با پیام فارسی."""
    raw = str(text or "").strip()
    try:
        value = int(float(raw.replace("٬", "").replace(",", ".")))
    except (TypeError, ValueError):
        raise ValueError(f"اندازهٔ فونت «{text}» عدد معتبری نیست (پیکسل)")
    if not (6 <= value <= 120):
        raise ValueError("اندازهٔ فونت باید بین ۶ تا ۱۲۰ پیکسل باشد")
    return value


def resolve_font_px(panel_font, default_font=None):
    """فونت مؤثر چاپ: اگر فونتِ کادر (PASS/FAIL) تنظیم شده و معتبر باشد همان، وگرنه فونت عمومی."""
    raw = str(panel_font or "").strip()
    if raw:
        try:
            return parse_font_px(raw)
        except ValueError:
            pass
    try:
        return parse_font_px(default_font) if default_font is not None else FONT_HEIGHT_PX
    except ValueError:
        return FONT_HEIGHT_PX


def parse_offset(text):
    """متن ورودی کاربر را به میلی‌متر (عدد) تبدیل می‌کند؛ در خطا ValueError با پیام فارسی."""
    raw = str(text or "").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw.replace("٬", "").replace(",", "."))
    except ValueError:
        raise ValueError(f"مقدار «{text}» یک عدد معتبر نیست (میلی‌متر وارد کنید)")
    if abs(value) > 100:
        raise ValueError("حداکثر انحراف مجاز ۱۰۰ میلی‌متر است")
    return value


def _layout_core(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                 offset_x_px=0, offset_y_px=0):
    """محاسبهٔ مشترک جای خطوط/کادر — هم layout_lines و هم measure_layout از این استفاده می‌کنند."""
    lines_text = str(text).splitlines() or [""]
    n = len(lines_text)
    blocks = n + (1 if box else 0)
    # تطبیق فونت/حاشیه با صفحهٔ واقعی: روی صفحهٔ کوچک (مثل برچسب 238x107px) هم چیزی روی برچسب می‌نشیند
    max_font = max(9, (page_height_px - 12) // (blocks + 1))
    font_height = min(font_height, max_font)
    eff_spacing = max(2, int(spacing * font_height / FONT_HEIGHT_PX))
    line_step = font_height + eff_spacing
    eff_margin = int(min(margin, max(2, page_width_px * 0.08), max(2, page_height_px * 0.08)))
    gap = max(2, int(10 * font_height / FONT_HEIGHT_PX))
    content_top = eff_margin + (line_step if box else 0) + gap
    lines = [(eff_margin + offset_x_px, content_top + offset_y_px + i * line_step, t)
             for i, t in enumerate(lines_text)]
    box_rect = None
    if box:
        height = line_step * (n + 1) + max(4, int(30 * font_height / FONT_HEIGHT_PX))
        bottom = min(eff_margin + height + offset_y_px, page_height_px - 1)
        box_rect = (eff_margin + offset_x_px, eff_margin + offset_y_px,
                    page_width_px - eff_margin + offset_x_px, bottom)
    return {"lines": lines, "box": box_rect, "font_height": font_height,
            "line_step": line_step, "eff_margin": eff_margin,
            "content_top": content_top, "page_width_px": page_width_px,
            "page_height_px": page_height_px}


def layout_lines(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                 offset_x_px=0, offset_y_px=0):
    """چیدن خطوط روی صفحه و مستطیل کادر (ریاضی خالص — جدا از GDI برای تست‌پذیری).

    offset_x_px / offset_y_px: شیفت جایگاه چاپ به پیکسل (مثبت = راست/پایین).
    خروجی: dict شامل lines (لیست (x, y, text)) و box (x1, y1, x2, y2) یا None.
    """
    core = _layout_core(text, box, page_width_px, page_height_px,
                        margin, font_height, spacing, offset_x_px, offset_y_px)
    return {"lines": core["lines"], "box": core["box"]}


def estimate_text_width(text, font_px):
    """برآورد عرض متن به پیکسل برای Vazirmatn بولد (بدون GDI؛ تخمینی ولی یکنوا در فونت).

    اندازهٔ تقریباً دقیق فقط با GetTextExtent در ویندوز به‌دست می‌آید؛
    این تابع برای پیش‌نمایش/هشدار کافی است.
    """
    try:
        font_px = float(font_px)
    except (TypeError, ValueError):
        return 0.0
    if font_px <= 0:
        return 0.0
    width = 0.0
    for ch in str(text):
        o = ord(ch)
        if ch == " ":
            width += 0.34
        elif ch in "ilI.,:;'!|()[]{}/\-–—،»«":
            width += 0.36
        elif ch.isdigit():
            width += 0.58
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFDFF:
            width += 0.64   # حروف فارسی/عربی در Vazirmatn
        elif ch.isupper():
            width += 0.70
        else:
            width += 0.56
    return int(round(width * font_px))


def measure_layout(text, box, page_width_px, page_height_px,
                   margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                   offset_x_px=0, offset_y_px=0, measure_fn=None):
    """سنجش دقیق خروجی: با این فونت و این جایگاه، متن چقدر کادر/صفحه را پر می‌کند.

    measure_fn: (text) -> width_px؛ اگر None باشد از estimate_text_width با فونت مؤثر استفاده می‌شود
    (در ویندوز، مسیر چاپ GDI واقعی را از GetTextExtent می‌گیرد).
    خروجی: dict با max_line_width، text_block_height، width_ratio (نسبت به ناحیهٔ چاپی)،
    height_ratio، پرچم‌های بیرون‌زدگی، fits (bool) و status ('ok'|'tight'|'overflow').
    """
    core = _layout_core(text, box, page_width_px, page_height_px,
                        margin, font_height, spacing, offset_x_px, offset_y_px)
    fnt = core["font_height"]
    mf = measure_fn or (lambda t: estimate_text_width(t, fnt))
    measured = []
    max_line_width = 0
    for x, y, line in core["lines"]:
        w = int(mf(line))
        max_line_width = max(max_line_width, w)
        measured.append((x, y, line, w))
    eff_margin = core["eff_margin"]
    content_width = max(1, page_width_px - 2 * eff_margin)
    n = len(measured)
    text_block_height = (n - 1) * core["line_step"] + fnt if n else 0
    box_rect = core["box"]
    used_height = (box_rect[3] - box_rect[1]) if box_rect else text_block_height
    max_end_x = max((x + w for x, _, _, w in measured), default=0)
    min_start_x = min((x for x, _, _, _ in measured), default=0)
    top_y = box_rect[1] if box_rect else (core["content_top"] + offset_y_px)
    bottom_y = (box_rect[3] if box_rect else core["content_top"] + offset_y_px + text_block_height)
    off_left = min_start_x < 0
    off_right = max_end_x > page_width_px
    off_top = top_y < 0
    off_bottom = bottom_y > page_height_px
    fits = not (off_left or off_right or off_top or off_bottom) and max_line_width <= content_width
    width_ratio = max_line_width / content_width
    height_ratio = used_height / max(1, page_height_px)
    if not fits:
        status = "overflow"
    elif width_ratio > 0.9 or height_ratio > 0.85:
        status = "tight"
    else:
        status = "ok"
    return {"lines": measured, "box": box_rect, "font_height": fnt,
            "eff_margin": eff_margin, "line_step": core["line_step"],
            "max_line_width": int(max_line_width),
            "text_block_height": int(text_block_height),
            "used_height": int(used_height),
            "content_width": int(content_width),
            "width_ratio": round(width_ratio, 4),
            "height_ratio": round(height_ratio, 4),
            "off_left": off_left, "off_right": off_right,
            "off_top": off_top, "off_bottom": off_bottom,
            "fits": bool(fits), "status": status}


def auto_fit_font(text, box, page_width_px, page_height_px,
                  font_min=6, font_max=120, target_ratio=0.92,
                  margin=PAGE_MARGIN_PX, spacing=LINE_SPACING_PX,
                  offset_x_px=0, offset_y_px=0, measure_fn=None):
    """بزرگ‌ترین فونتی که متن با آن داخل ناحیهٔ چاپی جا می‌شود را برمی‌گرداند (۶..۱۲۰).

    اگر هیچ فونتی جا نشود، font_min برمی‌گردد (و fits=False در گزارش مشخص است).
    """
    font_min = max(1, int(font_min))
    font_max = max(font_min, int(font_max))

    def fits(f):
        m = measure_layout(text, box, page_width_px, page_height_px,
                           margin=margin, font_height=f, spacing=spacing,
                           offset_x_px=offset_x_px, offset_y_px=offset_y_px,
                           measure_fn=measure_fn)
        return m["fits"] and m["width_ratio"] <= target_ratio

    if not fits(font_min):
        return font_min
    lo, hi, best = font_min, font_max, font_min
    while lo <= hi:
        mid = (lo + hi) // 2
        if fits(mid):
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return best


# -------------------------------------------------------------------
# چاپ با DEVMODE صریح — روش برنامه‌های حرفه‌ای (Word/Chromium/novaPDF)
# به‌جای تکیه بر پیش‌فرض درایور، خودِ job این DEVMODE را حمل می‌کند.
# -------------------------------------------------------------------
_DM_OUT_DEFAULT = 0x00000001
_DM_OUT_BUFFER = 0x00000002
_DM_IN_BUFFER = 0x00000008
DM_PAPERSIZE = 0x00000002
DM_PAPERLENGTH = 0x00000004
DM_PAPERWIDTH = 0x00000008

if sys.platform == "win32":
    import ctypes as _ctypes
    from ctypes import wintypes as _wintypes

    class DEVMODEW(_ctypes.Structure):
        _fields_ = [
            ("dmDeviceName", _wintypes.WCHAR * 32),
            ("dmSpecVersion", _wintypes.WORD),
            ("dmDriverVersion", _wintypes.WORD),
            ("dmSize", _wintypes.WORD),
            ("dmDriverExtra", _wintypes.WORD),
            ("dmFields", _wintypes.DWORD),
            ("dmOrientation", _wintypes.SHORT),
            ("dmPaperSize", _wintypes.SHORT),
            ("dmPaperLength", _wintypes.SHORT),
            ("dmPaperWidth", _wintypes.SHORT),
            ("dmScale", _wintypes.SHORT),
            ("dmCopies", _wintypes.SHORT),
            ("dmDefaultSource", _wintypes.SHORT),
            ("dmPrintQuality", _wintypes.SHORT),
            ("dmColor", _wintypes.SHORT),
            ("dmDuplex", _wintypes.SHORT),
            ("dmYResolution", _wintypes.SHORT),
            ("dmTTOption", _wintypes.SHORT),
            ("dmCollate", _wintypes.SHORT),
            ("dmFormName", _wintypes.WCHAR * 32),
            ("dmLogPixels", _wintypes.WORD),
            ("dmBitsPerPel", _wintypes.DWORD),
            ("dmPelsWidth", _wintypes.DWORD),
            ("dmPelsHeight", _wintypes.DWORD),
            ("dmDisplayFlags", _wintypes.DWORD),
            ("dmDisplayFrequency", _wintypes.DWORD),
            ("dmICMMethod", _wintypes.DWORD),
            ("dmICMIntent", _wintypes.DWORD),
            ("dmMediaType", _wintypes.DWORD),
            ("dmDitherType", _wintypes.DWORD),
            ("dmReserved1", _wintypes.DWORD),
            ("dmReserved2", _wintypes.DWORD),
            ("dmPanningWidth", _wintypes.DWORD),
            ("dmPanningHeight", _wintypes.DWORD),
        ]


def _build_custom_devmode_buffer(printer_name, width_mm, height_mm):
    """DEVMODE واقعیِ کاربر را می‌گیرد و فقط ابعاد کاغذ را DMPAPER_USER می‌کند.

    خروجی: (buffer, size_bytes). بافر را تا پایان عمرِ DC باید زنده نگه داشت.
    روی خطا RuntimeError — فراخواننده معمولاً به CreatePrinterDC برمی‌گردد.
    """
    if sys.platform != "win32":
        raise RuntimeError("DEVMODE صریح فقط روی ویندوز در دسترس است")
    try:
        w, h = float(width_mm), float(height_mm)
    except (TypeError, ValueError):
        raise ValueError("ابعاد لیبل باید عدد باشند (میلی‌متر)")
    if not (5 <= w <= 300 and 5 <= h <= 300):
        raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
    winspool = _ctypes.windll.winspool.drv
    hPrinter = _wintypes.HANDLE()
    if not winspool.OpenPrinterW(printer_name, _ctypes.byref(hPrinter), None):
        raise RuntimeError(f"باز کردن پرینتر «{printer_name}» ناموفق بود")
    try:
        n = int(winspool.DocumentPropertiesW(0, hPrinter, printer_name, None, None, 0))
        if n <= 0:
            raise RuntimeError("DocumentProperties اندازهٔ بافر DEVMODE را نداد")
        buf = (_ctypes.c_byte * n)()
        if int(winspool.DocumentPropertiesW(0, hPrinter, printer_name, buf, None,
                                            _DM_OUT_DEFAULT)) < 0:
            raise RuntimeError("خواندن DEVMODE پیش‌فرض کاربر ناموفق بود")
        dm = _ctypes.cast(buf, _ctypes.POINTER(DEVMODEW)).contents
        if int(dm.dmSize) > n:
            raise RuntimeError(f"dmSize ({dm.dmSize}) از اندازهٔ بافر ({n}) بزرگ‌تر است")
        dm.dmFields = int(dm.dmFields) | DM_PAPERSIZE | DM_PAPERLENGTH | DM_PAPERWIDTH
        dm.dmPaperSize = DMPAPER_USER
        dm.dmPaperLength = int(round(h * 10))   # دهم میلی‌متر
        dm.dmPaperWidth = int(round(w * 10))
        # اعتبارسنجی/ادغام با درایور — مانند نمونهٔ رسمی مایکروسافت
        try:
            winspool.DocumentPropertiesW(0, hPrinter, printer_name, buf, buf,
                                          _DM_IN_BUFFER | _DM_OUT_BUFFER)
        except Exception:
            debug_log("هشدار: ادغام DEVMODE با درایور ناموفق بود؛ از بافر تنظیم‌شده استفاده می‌شود")
        return buf, n
    finally:
        winspool.ClosePrinter(hPrinter)


def _create_dc_with_devmode(printer_name, width_mm, height_mm):
    """CDC با DEVMODE صریح می‌سازد (روش Word/Chromium). خروجی: (cdc, buffer)."""
    buf, _n = _build_custom_devmode_buffer(printer_name, width_mm, height_mm)
    gdi32 = _ctypes.windll.gdi32
    hdc = gdi32.CreateDCW("WINSPOOL", printer_name, None, buf)
    if not hdc:
        raise RuntimeError("CreateDCW با DEVMODE صریح شکست خورد")
    try:
        win32print, win32ui, win32con = _load_win32()
        cdc = win32ui.CreateDCFromHandle(hdc)
        return cdc, buf
    except Exception:
        gdi32.DeleteDC(hdc)
        raise


def get_physical_caps(printer_name):
    """ابعاد فیزیکی/ناحیهٔ چاپی را از درایور می‌خواند → dict یا None (بهترین تلاش، فقط ویندوز)."""
    if sys.platform != "win32":
        return None
    try:
        win32print, win32ui, win32con = _load_win32()
        cdc = win32ui.CreateDC()
        cdc.CreatePrinterDC(printer_name)
        try:
            return {
                "printable_px": (cdc.GetDeviceCaps(8), cdc.GetDeviceCaps(10)),
                "printable_mm": (cdc.GetDeviceCaps(4), cdc.GetDeviceCaps(6)),
                "physical_px": (cdc.GetDeviceCaps(PHYSICALWIDTH), cdc.GetDeviceCaps(PHYSICALHEIGHT)),
                "physical_offset_px": (cdc.GetDeviceCaps(PHYSICALOFFSETX), cdc.GetDeviceCaps(PHYSICALOFFSETY)),
                "dpi": (cdc.GetDeviceCaps(LOGPIXELSX), cdc.GetDeviceCaps(LOGPIXELSY)),
            }
        finally:
            cdc.DeleteDC()
    except Exception:
        return None


def format_physical_caps(caps):
    """format_physical_caps(dict|None) → رشتهٔ فارسی نمایش (خالص — قابل تست)."""
    if not caps:
        return "🖨️ ابعاد فیزیکی چاپگر: در دسترس نیست (ویندوز/درایور)"
    pw, ph = caps.get("printable_px", (0, 0))
    wmm, hmm = caps.get("printable_mm", (0, 0))
    pwpx, phpx = caps.get("physical_px", (0, 0))
    ox, oy = caps.get("physical_offset_px", (0, 0))
    dpi_x, _ = caps.get("dpi", (0, 0))
    return (f"🖨️ فیزیک چاپگر: صفحه {pwpx}×{phpx}px | ناحیهٔ چاپی {pw}×{ph}px ({wmm}×{hmm}mm) | "
            f"آفست فیزیکی ({ox},{oy})px | {dpi_x}dpi")


def print_label(printer_name, text, box=False, job_name="ICT Printer",
                offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                paper_width_mm=None, paper_height_mm=None):
    """چاپ خاموش روی پرینتر انتخابی. در صورت خطا استثنا بالا می‌آید (گیرنده در app_core ثبت می‌کند).

    offset_x_mm / offset_y_mm: انحراف جایگاه چاپ برحسب میلی‌متر (مثبت = راست/پایین).
    font_height_px: اندازهٔ فونت چاپ (پیش‌فرض FONT_HEIGHT_PX).
    paper_width_mm / paper_height_mm: اگر داده شود، job با DEVMODE صریح (روش Word/Chromium) ارسال می‌شود.
    هر قدم به‌طور غیرمسدودکننده در print_debug.log ثبت می‌شود.
    """
    try:
        return _print_label_impl(printer_name, text, box, job_name,
                                 offset_x_mm, offset_y_mm, font_height_px,
                                 paper_width_mm, paper_height_mm)
    except Exception:
        debug_log("JOB شکست خورد:\n" + traceback.format_exc())
        raise


def _print_label_impl(printer_name, text, box=False, job_name="ICT Printer",
                      offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                      paper_width_mm=None, paper_height_mm=None):
    if not printer_name:
        raise RuntimeError("پرینتری انتخاب نشده است")
    if font_height_px is None:
        font_height_px = FONT_HEIGHT_PX
    else:
        font_height_px = parse_font_px(font_height_px)
    debug_log(f"JOB شروع — پرینتر={printer_name!r} آفست_mm=({offset_x_mm},{offset_y_mm}) فونت={font_height_px}px job={job_name!r}")
    try:
        win32print, win32ui, win32con = _load_win32()

        try:
            default = win32print.GetDefaultPrinter()
        except Exception:
            default = "?"
        if default and default != printer_name:
            debug_log(f"هشدار: پرینتر پیش‌فرض ویندوز «{default}» است ولی به «{printer_name}» ارسال شد")

        hDC = None
        devmode_keepalive = None
        if paper_width_mm is not None and paper_height_mm is not None:
            try:
                hDC, devmode_keepalive = _create_dc_with_devmode(printer_name, paper_width_mm, paper_height_mm)
                debug_log(f"CreateDC با DEVMODE صریح موفق — صفحه {paper_width_mm}×{paper_height_mm}mm (روش Word/Chromium)")
            except Exception:
                debug_log("DEVMODE صریح ناموفق بود — برگشت به CreatePrinterDC:\n" + traceback.format_exc())
                hDC = None
        if hDC is None:
            hDC = win32ui.CreateDC()
            hDC.CreatePrinterDC(printer_name)
            debug_log("CreatePrinterDC (پیش‌فرض درایور) موفق")
    except Exception:
        debug_log("خطا در راه‌اندازی چاپ:\n" + traceback.format_exc())
        raise
    try:
        HORZRES, VERTRES = 8, 10
        HORZSIZE, VERTSIZE = 4, 6
        page_w = hDC.GetDeviceCaps(HORZRES)
        page_h = hDC.GetDeviceCaps(VERTRES)
        try:
            phys_w = hDC.GetDeviceCaps(PHYSICALWIDTH)
            phys_h = hDC.GetDeviceCaps(PHYSICALHEIGHT)
            off_phys_x = hDC.GetDeviceCaps(PHYSICALOFFSETX)
            off_phys_y = hDC.GetDeviceCaps(PHYSICALOFFSETY)
            dpi_x = hDC.GetDeviceCaps(LOGPIXELSX)
            debug_log(f"فیزیک: صفحه {phys_w}x{phys_h}px | آفست فیزیکی=({off_phys_x},{off_phys_y}) | DPI={dpi_x}")
        except Exception:
            debug_log("ابعاد فیزیکی خوانده نشد (نادیده گرفته شد)")
        try:
            page_w_mm = hDC.GetDeviceCaps(HORZSIZE)
            page_h_mm = hDC.GetDeviceCaps(VERTSIZE)
            off_x_px = int(round(float(offset_x_mm) * page_w / page_w_mm)) if page_w_mm else 0
            # علامت Y معکوس است تا مثبت = به بالا برود (هم‌راستا با انتظار کاربر)
            off_y_px = -int(round(float(offset_y_mm) * page_h / page_h_mm)) if page_h_mm else 0
        except Exception:
            off_x_px = off_y_px = 0
        debug_log(f"صفحه={page_w}x{page_h}px | آفست=({offset_x_mm:g},{offset_y_mm:g})mm→({off_x_px},{off_y_px})px | تعداد_خطوط={len(str(text).splitlines())} | کادر={bool(box)}")
        if page_w < 400 or page_h < 200:
            debug_log("هشدار: «صفحهٔ» درایور بسیار کوچک است — احتمالاً Paper size در Printing Preferences روی برچسب/کاغذ کوچک تنظیم شده؛"
                      " اندازهٔ واقعی لیبل را آنجا انتخاب کنید، سپس روی خود دستگاه «Feed/Calibration» را ۴ ثانیه نگه دارید")
        font = None
        try:
            font = win32ui.CreateFont({"name": PRINT_FONT, "height": -int(font_height_px),
                                       "weight": 700, "quality": 1})
            hDC.SelectObject(font)
        except Exception:
            font = None
        mf = None
        if font is not None:
            try:
                mf = lambda t: int(hDC.GetTextExtent(t)[0])
            except Exception:
                mf = None
        lay = layout_lines(text, box, page_w, page_h,
                           font_height=font_height_px,
                           offset_x_px=off_x_px, offset_y_px=off_y_px)
        try:
            meas = measure_layout(text, box, page_w, page_h,
                                  font_height=font_height_px,
                                  offset_x_px=off_x_px, offset_y_px=off_y_px,
                                  measure_fn=mf)
            eff = meas["font_height"]
            debug_log(f"سنجش: فونت_مؤثر={eff}px | بیشینه_خط={meas['max_line_width']}px "
                      f"({meas['width_ratio'] * 100:.0f}٪ ناحیه) | ارتفاع_مصرفی={meas['used_height']}px "
                      f"({meas['height_ratio'] * 100:.0f}٪ صفحه) | وضعیت={meas['status']}"
                      + ("" if mf else " | اندازه‌گیری تخمینی (GDI در دسترس نبود)"))
            if meas["status"] == "overflow":
                debug_log("⚠ هشدار: محتوا از لبه‌های صفحه بیرون می‌زند — فونت را کوچک‌تر کنید یا جایگاه را صفر کنید؛ "
                          + (f"افست_راست/چپ={meas['off_right'] or meas['off_left']} "
                             f"پایین/بالا={meas['off_bottom'] or meas['off_top']}"))
        except Exception:
            debug_log("سنجش ناموفق بود (نادیده گرفته شد):\n" + traceback.format_exc())

        hDC.StartDoc(job_name)
        debug_log("StartDoc موفق — کار در صف spool چاپ ویندوز قرار گرفت")
        hDC.StartPage()
        debug_log("StartPage موفق")
        pen = None
        try:
            if lay["box"]:
                # کادر صرفاً تزئینی است؛ اگر کشیده نشد، خودِ چاپ متن باید انجام شود
                try:
                    x1, y1, x2, y2 = lay["box"]
                    pen = win32ui.CreatePen(0, 6, 0)  # PS_SOLID, ضخامت ۶
                    hDC.SelectObject(pen)
                    hDC.Rectangle(x1, y1, x2, y2)
                except Exception:
                    pass
            for x, y, line in lay["lines"]:
                hDC.TextOut(x, y, line)
        finally:
            try:
                hDC.EndPage()
            finally:
                hDC.EndDoc()
    finally:
        for obj in (pen, font):
            try:
                if obj is not None:
                    obj.DeleteObject()
            except Exception:
                pass
        hDC.DeleteDC()
    debug_log("JOB پایان یافت (موفق)")



def get_devmode_summary(printer_name):
    """خلاصهٔ تنظیمات پیش‌فرض درایور (DEVMODE) را می‌خواند — روی ویندوز.

    بهترین تلاش: سطح ۸ (تنظیمات کاربر) سپس ۹ و سپس ۲ (پیش‌فرض). اگر pywin32
    DEVMODE را نتواند باز کند، فهرست خالی برمی‌گردد (به‌جای خطا).
    """
    win32print, _, _ = _load_win32()
    try:
        handle = win32print.OpenPrinter(printer_name)
    except Exception as exc:
        raise RuntimeError(f"باز کردن پرینتر ناموفق بود: {exc}")
    try:
        for level in (8, 9, 2):
            try:
                info = win32print.GetPrinter(handle, level)
            except Exception:
                continue
            if not isinstance(info, dict):
                continue
            dm = info.get("pDevMode")
            if isinstance(dm, dict) and dm:
                return summarize_devmode(dm)
            if any(k in info for k, _, _ in _DM_FIELDS):
                return summarize_devmode(info)
        return []
    finally:
        win32print.ClosePrinter(handle)


def list_forms(printer_name):
    """اندازه‌های فرم/کاغذی که درایور برای این پرینتر می‌شناسد — روی ویندوز."""
    win32print, _, _ = _load_win32()
    try:
        handle = win32print.OpenPrinter(printer_name)
    except Exception as exc:
        raise RuntimeError(f"باز کردن پرینتر ناموفق بود: {exc}")
    try:
        try:
            forms = win32print.EnumForms(handle, 2)
        except Exception as exc:
            raise RuntimeError(f"خواندن فرم‌ها/اندازه‌ها ناموفق بود: {exc}")
        return format_forms(forms)
    finally:
        win32print.ClosePrinter(handle)


def _print_ui_entry(switch, printer_name):
    """اجرای rundll32 printui.dll (ویندوز) — /e ترجیحات چاپ، /p خصویات، /k صفحهٔ تست."""
    import subprocess
    try:
        subprocess.Popen(["rundll32.exe", "printui.dll,PrintUIEntry", switch, "/n", printer_name])
    except Exception as exc:
        raise RuntimeError(f"باز کردن پنجرهٔ ویندوز ناموفق بود: {exc}")


def open_printer_preferences(printer_name):
    """«Printing Preferences» همین پرینتر را باز می‌کند (Paper size / Gap / …)."""
    _print_ui_entry("/e", printer_name)


def open_printer_properties(printer_name):
    """پنجرهٔ «خصویات پرینتر» ویندوز را باز می‌کند (پورت/درایور/اشتراک/امنیت)."""
    _print_ui_entry("/p", printer_name)


def print_windows_test_page(printer_name):
    """«چاپ صفحهٔ تست» ویندوز را برای همین پرینتر ارسال می‌کند."""
    _print_ui_entry("/k", printer_name)


def set_custom_paper_size(printer_name, width_mm, height_mm):
    """DEVMODE پیش‌فرضِ کاربر را برای این پرینتر روی اندازهٔ سفارشی (میلی‌متر) تنظیم می‌کند.

    بهترین تلاش روی سطح‌های ۸ (تنظیمات کاربر) ← ۹ ← ۲ (پیش‌فرض دستگاه).
    روی اکثر درایورها همین کار اندازهٔ چاپ را برای همهٔ برنامه‌ها اصلاح می‌کند.
    در خطا RuntimeError با پیام فارسی؛ ممکن است به دسترسی کافی ویندوز نیاز باشد.
    """
    win32print, _, _ = _load_win32()
    build_user_devmode({}, width_mm, height_mm)  # اعتبارسنجی زودهنگام
    try:
        handle = win32print.OpenPrinter(printer_name)
    except Exception as exc:
        raise RuntimeError(f"باز کردن پرینتر ناموفق بود: {exc}")
    try:
        for level in (8, 9, 2):
            try:
                info = win32print.GetPrinter(handle, level)
            except Exception:
                continue
            if not isinstance(info, dict):
                continue
            dm = info.get("pDevMode")
            if isinstance(dm, dict) and dm:
                patched = build_user_devmode(dm, width_mm, height_mm)
                info = dict(info)
                info["pDevMode"] = patched
            elif any(k in info for k, _, _ in _DM_FIELDS):
                patched = build_user_devmode(info, width_mm, height_mm)
                info = patched
            else:
                continue
            try:
                win32print.SetPrinter(handle, level, info, 0)
                return level
            except Exception:
                continue
        raise RuntimeError(
            "درایور این پرینتر اجازهٔ تنظیم اندازهٔ سفارشی را نداد "
            "(ممکن است به دسترسی کافی ویندوز نیاز باشد یا درایور مدیریت DEVMODE را نپذیرد). "
            "به‌جایش از Printing Preferences ← Paper size استفاده کنید.")
    finally:
        win32print.ClosePrinter(handle)

# -------------------------------------------------------------------
# سلف‌تست چاپ از خط فرمان:  python Code\printing.py "POSTEK C168/300S" [افقی میلی‌متر] [عمودی میلی‌متر]
# -------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    name = sys.argv[1] if len(sys.argv) > 1 else (get_default_printer() or "")
    if not name:
        print("پرینتری مشخص نشده و پیش‌فرضی هم یافت نشد.")
        sys.exit(2)
    off_x = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    off_y = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    font_px = int(sys.argv[4]) if len(sys.argv) > 4 else FONT_HEIGHT_PX
    print(f"در حال چاپ تست روی: {name} — جایگاه X={off_x}mm Y={off_y}mm فونت={font_px}px")
    try:
        print_label(name, "ICT Printer SELF-TEST\nچاپ آزمایشی موفق بود", box=True,
                    offset_x_mm=off_x, offset_y_mm=off_y, font_height_px=font_px)
        print("✅ دستور چاپ ارسال شد؛ کاغذ را بررسی کنید.")
    except Exception as exc:
        print(f"❌ خطای چاپ: {exc}")
        sys.exit(1)
