# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط چاپ ویندوز (win32print/GDI) — آفلاین؛ فقط روی ویندوز با pywin32
# Version: 1.48.0
# -------------------------------------------------------------------
# نکته: این ماژول روی سیستم‌های غیر ویندوزی هم import می‌شود (تست‌ها آنلایمنت مسیر چاپ واقعی را لمس نمی‌کنند).

PAGE_MARGIN_PX = 48
FONT_HEIGHT_PX = 34
LINE_SPACING_PX = 12
PRINT_DPI = 203          # تفکیک رایج لیبل‌پرینترهای حرارتی (۸ نقطه بر میلی‌متر)
PX_PER_MM = PRINT_DPI / 25.4

import datetime
import os
import subprocess
import sys
import traceback

import text_style          # ۱.۴۵.۰: سبک متن (ضخیم/مورب/زیرخط/خط‌خورده)

try:
    import fonts as _fonts_mod
    PRINT_FONT = _fonts_mod.UI_FONT
except Exception:
    PRINT_FONT = "Vazirmatn"


import logging

logger = logging.getLogger(__name__)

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
    عرض/ارتفاع خارج از بازهٔ ۵ تا ۳۰۰ میلی‌متر ← ValueError.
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


# ارقام فارسی/عربی → لاتین (۱.۴۲.۱): کاربر با کیبورد فارسی «۴۸» می‌نویسد و قبلاً
# همان مقدار بی‌صدا نامعتبر می‌شد و فونت به پیش‌فرض برمی‌گشت («فونت ذخیره نمی‌شود»).
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text):
    """ارقام فارسی/عربی و ممیز «٫» را به شکل لاتین برمی‌گرداند (بدون تغییر بقیهٔ متن)."""
    raw = str(text if text is not None else "").strip()
    return raw.translate(_DIGITS).replace("٫", ".")


class PartialPrintError(RuntimeError):
    def __init__(self, completed, total, cause):
        self.completed = completed
        self.total = total
        super().__init__(f"{completed} از {total} نسخه به چاپگر ارسال شد؛ ادامه ناموفق بود: {cause}")


class PrinterNotReadyError(RuntimeError):
    """پرینتر آماده نیست و کار چاپ نشد (خاموش/آفلاین/خطای درایور).

    ``code`` یکی از: ``offline`` · ``unavailable`` · ``error`` · ``out_of_paper`` ·
    ``paper_jam`` · ``door_open`` · … پیام همیشه فارسی و شامل دلیلِ برگشتیِ
    درایور است تا کاربر بداند چه شده (بازخورد صاحب پروژه — ۱.۶۶.۵۱).
    """

    def __init__(self, message, code="not_ready"):
        super().__init__(message)
        self.code = code


# نام ثابت‌های win32print (winspool) + کد + آیا جلوی چاپ را می‌گیرد + پیام فارسی.
# فقط با getattr خوانده می‌شوند؛ ثابتِ ناموجودِ نسخهٔ نصب‌شده رد می‌شود
# (حدس زدن مقدار هگزادسیمال ممنوع — دلیلِ تست‌پذیری با ماژول جعلی).
_PRINTER_STATUS_FLAGS = (
    ("PRINTER_STATUS_OFFLINE", "offline", True,
     "پرینتر آفلاین است (خاموش یا کابل/شبکه قطع)"),
    ("PRINTER_STATUS_ERROR", "error", True,
     "پرینتر خطای سخت‌افزاری گزارش می‌دهد"),
    ("PRINTER_STATUS_PAPER_JAM", "paper_jam", True,
     "کاغذ/لیبل در پرینتر گیر کرده است"),
    ("PRINTER_STATUS_PAGE_PAPER_JAM", "paper_jam", True,
     "کاغذ/لیبل در پرینتر گیر کرده است"),
    ("PRINTER_STATUS_OUT_OF_PAPER", "out_of_paper", True,
     "کاغذ/لیبل تمام شده است"),
    ("PRINTER_STATUS_PAPER_OUT", "out_of_paper", True,
     "کاغذ/لیبل تمام شده است"),
    ("PRINTER_STATUS_DOOR_OPEN", "door_open", True,
     "درِ پرینتر باز است"),
    ("PRINTER_STATUS_NO_TONER", "no_toner", True,
     "تونر/ریبون تمام است"),
    ("PRINTER_STATUS_OUT_OF_MEMORY", "out_of_memory", True,
     "حافظهٔ پرینتر پر شده است"),
    ("PRINTER_STATUS_OUTPUT_BIN_FULL", "output_bin_full", True,
     "سینی خروجی پرینتر پر شده است"),
    ("PRINTER_STATUS_PENDING_DELETION", "pending_deletion", True,
     "پرینتر در حال حذف یا تغییر است"),
    ("PRINTER_STATUS_SERVER_UNKNOWN", "server_unknown", True,
     "وضعیت پرینتر از سرور چاپ خوانده نمی‌شود"),
    # این‌ها جلوی چاپ را نمی‌گیرند (اسپولر خودش نوبت می‌دهد / در حال کار است):
    ("PRINTER_STATUS_BUSY", "busy", False, "پرینتر مشغول است"),
    ("PRINTER_STATUS_INITIALIZING", "initializing", False,
     "پرینتر در حال راه‌اندازی است"),
    ("PRINTER_STATUS_IO_ACTIVE", "io_active", False,
     "پرینتر در حال تبادل اطلاعات است"),
)


def check_printer_ready(printer_name):
    """برگشتی‌های درایور پرینتر را می‌خواند — قبل/بعد از ارسال کار.

    خروجی: ``(ok, code, message)`` — وقتی ``ok`` False است، ``message`` به
    فارسی دقیقاً می‌گوید چه چیزی جلوی چاپ را گرفته (خاموش/آفلاین/کاغذ/خطا/…).

    خواندنِ وضعیت شکست بخورد (بدون pywin32 یا دادهٔ غیرمنتظره) ⇒ ``ok=True``
    با کد ``unknown`` — نباید به خاطر ناتوانی در قضاوت، چاپِ سالم متوقف شود.
    """
    try:
        win32print, _, _ = _load_win32()
    except Exception:
        return True, "unknown", ""
    handle = None
    try:
        try:
            handle = win32print.OpenPrinter(printer_name)
            info = win32print.GetPrinter(handle, 2)
        except Exception as exc:
            return False, "unavailable", (
                f"پرینتر در دسترس نیست (خاموش، قطع یا حذف شده): {exc}")
        try:
            status = int(info.get("Status") or 0)
            attributes = int(info.get("Attributes") or 0)
        except (AttributeError, TypeError, ValueError):
            return True, "unknown", ""
        work_offline = getattr(win32print, "PRINTER_ATTRIBUTE_WORK_OFFLINE", None)
        # isinstance: روی ماژولِ جعلی (Mock) getattr برای هر نامی Mock می‌سازد
        if isinstance(work_offline, int) and work_offline and (attributes & work_offline):
            return False, "offline", ("در ویندوز «کار بدون اتصال (Work offline)» "
                                      "برای این پرینتر فعال است.")
        reasons = []
        blocked_code = ""
        for name, code, blocks, fa in _PRINTER_STATUS_FLAGS:
            flag = getattr(win32print, name, None)
            if not isinstance(flag, int) or not flag or not (status & flag):
                continue
            if not blocks:
                debug_log(f"وضعیت پرینتر (بدون توقف چاپ): {name}")
                continue
            reasons.append(fa)
            blocked_code = blocked_code or code
        if reasons:
            return False, blocked_code or "not_ready", "؛ ".join(reasons)
        return True, "ok", ""
    finally:
        if handle is not None:
            try:
                win32print.ClosePrinter(handle)
            except Exception:
                logger.debug("close printer failed", exc_info=True)


def parse_copies(value):
    raw = normalize_digits(str(value if value is not None else '').strip())
    if not raw.isascii() or not raw.isdigit() or not 1 <= int(raw) <= 100:
        raise ValueError("تعداد چاپ باید عدد صحیح بین ۱ تا ۱۰۰ باشد")
    return int(raw)


def print_copies(printer_module, copies, *args, **kwargs):
    count = parse_copies(copies)
    for index in range(count):
        try:
            printer_module.print_label(*args, **kwargs)
        except Exception as exc:
            raise PartialPrintError(index, count, exc) from exc


def parse_font_px(text):
    """متن کاربر را به اندازهٔ فونت چاپ (پیکسل) تبدیل می‌کند؛ بازه ۶ تا ۱۲۰. در خطا ValueError با پیام فارسی."""
    raw = str(text or "").strip()
    try:
        value = int(float(normalize_digits(raw).replace("٬", "").replace(",", ".")))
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
        value = float(normalize_digits(raw).replace("٬", "").replace(",", "."))
    except ValueError:
        raise ValueError(f"مقدار «{text}» یک عدد معتبر نیست (میلی‌متر وارد کنید)")
    if abs(value) > 100:
        raise ValueError("حداکثر انحراف مجاز ۱۰۰ میلی‌متر است")
    return value


PRINT_SHIFT_X_KEY = "print_shift_x_mm"
PRINT_SHIFT_Y_KEY = "print_shift_y_mm"


def print_shift(get_kv):
    """جابه‌جایی کلی چاپ (mm) از kv — مثبت X = راست، مثبت Y = بالا (مثل آفست).

    خالی/نامعتبر/بیرون از ±۱۰۰ = صفر تا kv دست‌کاری‌شده هرگز چاپ را نشکند.
    """
    values = []
    for key in (PRINT_SHIFT_X_KEY, PRINT_SHIFT_Y_KEY):
        try:
            values.append(parse_offset(get_kv(key, "")))
        except (ValueError, TypeError):
            values.append(0.0)
    return (values[0], values[1])


def apply_print_shift(offset_x_mm, offset_y_mm, shift_mm=None):
    """افزودن جابه‌جایی کلی به آفست — تنها نقطهٔ اعمال در مسیر چاپ (قانون ۱۳).

    آفست ذخیره‌شدهٔ هر کادر خالص می‌ماند؛ این لایه لحظهٔ چاپ جمع می‌شود.
    """
    sx, sy = shift_mm if shift_mm else (0.0, 0.0)
    return float(offset_x_mm) + float(sx), float(offset_y_mm) + float(sy)


PREVIEW_MARGIN_MM = 10.0        # حداقل فاصلهٔ صفحهٔ سفید از لیبل، از هر طرف


def preview_canvas_mm(label_w_mm, label_h_mm, want_w_mm=None, want_h_mm=None):
    """ابعاد صفحهٔ سفید (mm) را برمی‌گرداند؛ حداقل = لیبل + ۱۰mm از هر طرف.

    چرا؟ جابه‌جایی باید محدود باشد؛ کاربر نباید بتواند تا بی‌نهایت کادر را ببرد.
    هر چه صفحهٔ سفید بزرگ‌تر باشد، فضای حرکت بیشتر است. حداقل ۱۰mm از هر طرف
    تضمین می‌کند حداقل یک نوار قابل‌دیدن دور لیبل برای تنظیم بماند.

    ورودی نامعتبر، صفر، منفی یا کمتر از حداقل → به حداقل بالا می‌رود (نه خطا).
    """
    try:
        lw, lh = float(label_w_mm), float(label_h_mm)
    except (TypeError, ValueError):
        raise ValueError("ابعاد لیبل نامعتبر است")
    if lw <= 0 or lh <= 0:
        raise ValueError("ابعاد لیبل باید مثبت باشد")
    min_w = lw + 2 * PREVIEW_MARGIN_MM
    min_h = lh + 2 * PREVIEW_MARGIN_MM

    def pick(want, minimum):
        try:
            value = float(want)
        except (TypeError, ValueError):
            return minimum
        if value != value or value <= 0:      # NaN یا غیرمثبت
            return minimum
        return max(minimum, value)

    return round(pick(want_w_mm, min_w), 2), round(pick(want_h_mm, min_h), 2)


def offset_room_for_text(label_w_mm, label_h_mm, canvas_w_mm, canvas_h_mm,
                         text_w_mm=0.0, text_h_mm=0.0,
                         text_x_mm=0.0, text_y_mm=0.0):
    """بازهٔ مجاز آفست را طوری می‌دهد که **خودِ متن** در صفحهٔ سفید بماند.

    این تابع جای فرمول قدیمی `(canvas - label) / 2` را گرفته است. آن فرمول
    ابعاد **لیبل** را از صفحه کم می‌کرد، یعنی آفست را محدود می‌کرد نه متن را.
    نتیجه: متن به لبهٔ صفحه نمی‌رسید و همیشه یک حاشیهٔ مرده باقی می‌ماند —
    گزارش صاحب پروژه: «باید خود متن رو توی همه کادر سفید جابجا کنی و داری
    ابعاد لیبل رو ازش کم می‌کنی».

    همهٔ مختصات بر حسب mm و در فضای لیبل:
      - `canvas_w_mm × canvas_h_mm` اندازهٔ صفحهٔ سفید
      - `label_w_mm × label_h_mm` اندازهٔ لیبل (وسط صفحه نشسته)
      - `text_w_mm × text_h_mm` اندازهٔ جعبهٔ متن
      - `text_x_mm, text_y_mm` موقعیت طبیعی متن وقتی آفست صفر است

    خروجی: `(min_x, max_x, min_y, max_y)` — بازهٔ مجاز آفست.

    ریاضیات: لبهٔ چپ صفحه در مختصات لیبل `-(canvas_w-label_w)/2` است و لبهٔ
    راست `+(canvas_w+label_w)/2`. متن با آفست `o` از `text_x + o` شروع می‌شود،
    پس هر دو سر متن باید داخل صفحه بمانند.
    """
    try:
        lw, lh = float(label_w_mm), float(label_h_mm)
        cw, ch = float(canvas_w_mm), float(canvas_h_mm)
        tw, th = max(0.0, float(text_w_mm)), max(0.0, float(text_h_mm))
        tx, ty = float(text_x_mm), float(text_y_mm)
    except (TypeError, ValueError):
        raise ValueError("مقادیر ابعاد نامعتبر است")
    if lw <= 0 or lh <= 0 or cw <= 0 or ch <= 0:
        raise ValueError("ابعاد باید مثبت باشد")

    # لبه‌های صفحهٔ سفید در مختصات لیبل
    left = -(cw - lw) / 2.0
    right = lw + (cw - lw) / 2.0
    top = -(ch - lh) / 2.0
    bottom = lh + (ch - lh) / 2.0

    # ⚠ دو دستگاه مختصات:
    #   - `ty` گوشهٔ بالا-چپ متن است با محور Y رو به **پایین** (y0=65px یعنی
    #     ۵.۵mm از بالای لیبل).
    #   - قرارداد آفست: Y مثبت = بالا، پس آفست مثبت `ty` را کم می‌کند.
    # بالای متن روی لبهٔ بالا: ty - o = top ⇒ o = ty - top
    # پایین متن روی لبهٔ پایین: ty + th - o = bottom ⇒ o = ty + th - bottom
    # ۱.۵۲.۲ (درخواست صاحب پروژه): برای متن‌های بزرگ (یا وقتی کاربر می‌خواهد
    # متن را تا لبه ببرد و تهش بیرون بیفتد)، نباید بازه به یک نقطه قفل شود.
    # شروع متن (tx, ty) همیشه می‌تواند در کل عرض/ارتفاع صفحهٔ سفید حرکت کند و
    # اگر متن از صفحه بزرگ‌تر بود، انتهای آن هم می‌تواند به داخل صفحه کشیده شود.
    min_x = min(left - tx, right - tx - tw)
    max_x = right - tx
    min_y = ty - bottom
    max_y = max(ty - top, ty + th - top)

    return round(min_x, 2), round(max_x, 2), round(min_y, 2), round(max_y, 2)


def clamp_offset_to_room(offset_x_mm, offset_y_mm, room):
    """آفست را داخل بازهٔ `(min_x, max_x, min_y, max_y)` نگه می‌دارد (خالص)."""
    try:
        ox, oy = float(offset_x_mm), float(offset_y_mm)
        min_x, max_x, min_y, max_y = (float(v) for v in room)
    except (TypeError, ValueError):
        raise ValueError("آفست یا بازهٔ مجاز نامعتبر است")
    clamp = lambda v, lo, hi: max(lo, min(hi, v))       # noqa: E731
    return round(clamp(ox, min_x, max_x), 2), round(clamp(oy, min_y, max_y), 2)


def clamp_offset_to_canvas(offset_x_mm, offset_y_mm, label_w_mm, label_h_mm,
                           canvas_w_mm, canvas_h_mm):
    """آفست را به فضای «صفحهٔ سفید منهای لیبل» محدود می‌کند (خالص، بدون متن).

    ⚠ این تابع **خود متن** را در نظر نمی‌گیرد. از v1.31.12 پیش‌نمایش از
    `offset_room_for_text` استفاده می‌کند، وگرنه متن هرگز به لبهٔ صفحه نمی‌رسد.
    برای محاسباتی می‌ماند که متن ندارند (مثل محدود کردن مقدار ذخیره‌شده).
    """
    try:
        ox, oy = float(offset_x_mm), float(offset_y_mm)
        lw, lh = float(label_w_mm), float(label_h_mm)
        cw, ch = float(canvas_w_mm), float(canvas_h_mm)
    except (TypeError, ValueError):
        raise ValueError("مقادیر آفست/ابعاد نامعتبر است")
    room_x = max(0.0, (cw - lw) / 2.0)
    room_y = max(0.0, (ch - lh) / 2.0)
    clamp = lambda v, room: max(-room, min(room, v))    # noqa: E731
    return round(clamp(ox, room_x), 2), round(clamp(oy, room_y), 2)


def label_border_rect(origin_x, origin_y, width, height):
    """مستطیل «اندازهٔ لیبل» برای نمایش در پیش‌نمایش (خالص، بدون UI).

    خط‌چین دور همین مستطیل کشیده می‌شود تا کاربر مرز واقعی لیبل را ببیند،
    نه دور کادر متن. عرض/ارتفاع هر چه باشد، هیچ‌گاه مقدار منفی نمی‌دهد.
    """
    x1 = max(0, int(origin_x))
    y1 = max(0, int(origin_y))
    x2 = max(x1, int(origin_x) + max(0, int(width)))
    y2 = max(y1, int(origin_y) + max(0, int(height)))
    return x1, y1, x2, y2


OFFSET_LIMIT_MM = 100.0          # همان سقف parse_offset


def nudge_offset(offset, direction, step):
    """آفست را یک گام در جهت خواسته‌شده جابه‌جا می‌کند (خالص، بدون UI).

    offset: (x_mm, y_mm) — قرارداد: X مثبت = راست، Y مثبت = **بالا**
    direction: left / right / up / down
    step: اندازهٔ گام به میلی‌متر (Ctrl = نصف گام)

    خروجی: (x_mm, y_mm) تازه، محدود به بازهٔ مجاز ±۱۰۰mm.
    جهتنامهٔ ناشناس → ValueError (نه تغییر بی‌صدا).
    """
    try:
        x, y = float(offset[0]), float(offset[1])
        step = abs(float(step))
    except (TypeError, ValueError, IndexError):
        raise ValueError("آفست یا گام نامعتبر است")
    if direction == "left":
        x -= step
    elif direction == "right":
        x += step
    elif direction == "up":
        y += step
    elif direction == "down":
        y -= step
    else:
        raise ValueError(f"جهت ناشناس: {direction}")
    clamp = lambda v: max(-OFFSET_LIMIT_MM, min(OFFSET_LIMIT_MM, v))   # noqa: E731
    return clamp(round(x, 2)), clamp(round(y, 2))


def _layout_core(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                 offset_x_px=0, offset_y_px=0, clamp=False):
    """محاسبهٔ مشترک جای خطوط/کادر — هم layout_lines و هم measure_layout از این استفاده می‌کنند.

    مورد۲ (۱.۶۶.۵۲): پیش‌فرض **آزاد** است — هیچ برش یا جابه‌جایی خودکاری در کار نیست؛
    جای واقعی همانی است که کاربر تنظیم کرده و چاپ همان را می‌فرستد.

    clamp=True فقط ابزار **تشخیص** است (سنجش «اگر محدود می‌شد کجا می‌ایستاد» برای
    هشدار بیرون‌زدگی)؛ درایور لیبل‌پرینتر خودش تصمیم می‌گیرد محتوای بیرون صفحه را
    چاپ کند یا «صفحهٔ بعد» بگیرد — برنامه جلوی آن را نمی‌گیرد و فقط هشدار می‌دهد.
    """
    lines_text = str(text).splitlines() or [""]
    n = len(lines_text)
    # ۱.۴۹.۲ (رفع باگ اندازهٔ فونت در برگهٔ شاهد و متن‌های چندخطی):
    # قبلاً `font_height = min(font_height, (page_height_px - 12) // (blocks + 1))`
    # فونت انتخابی کاربر را روی لیبل‌های کوچک (مثل ۵ خط برگهٔ شاهد) به ۱۱–۱۶px قفل
    # می‌کرد و بزرگ‌کردن فونت هیچ اثری نداشت! حالا اندازهٔ فونت کاربر عیناً اعمال می‌شود.
    font_height = max(9, int(font_height))
    eff_spacing = max(2, int(spacing * font_height / FONT_HEIGHT_PX))
    line_step = font_height + eff_spacing
    eff_margin = int(min(margin, max(2, page_width_px * 0.08), max(2, page_height_px * 0.08)))
    gap = max(2, int(10 * font_height / FONT_HEIGHT_PX))

    # ---- کادر ثابت + آفست ایمن (v1.31.4) ----
    # ۱) کادر مرز لیبل است و **همیشه ثابت** می‌ماند: کاربر متن را نسبت به آن تنظیم
    #    می‌کند («کادر سفید زیر نوشته چرا جابه‌جا می‌شه، اون باید ثابت بمونه»).
    # ۲) آفست فقط متن را جابه‌جا می‌کند و متن هرگز از **صفحه** بیرون نمی‌زند:
    #    درایور لیبل‌پرینتر محتوای بیرون از ناحیه را «صفحهٔ بعد» می‌گیرد
    #    → کاغذ جلو می‌رود و جای متن می‌پرد.
    block_h = line_step * n
    content_top = eff_margin + (line_step if box else 0) + gap
    widest = max((estimate_text_width(t, font_height) for t in lines_text), default=0)

    if box:
        box_h = line_step * (n + 1) + max(4, int(30 * font_height / FONT_HEIGHT_PX))
        box_rect = (eff_margin, eff_margin,
                    max(eff_margin + 1, min(page_width_px - eff_margin, page_width_px - 1)),
                    max(eff_margin + 1, min(eff_margin + box_h, page_height_px - 1)))
    else:
        box_rect = None

    # ---- مرز مؤثر متن (v1.31.4) ----
    # قید سخت: متن هرگز از **صفحه** بیرون نزند (وگرنه درایور آن را «صفحهٔ بعد»
    # می‌گیرد). کادر مرز چاپ نیست — فقط یک قاب تزئینی با فاصلهٔ کم از لبهٔ صفحه
    # است؛ اگر متن را داخل همان قاب حبس کنیم، روی لیبل ۱۶mm آفست چپ عملاً صفر
    # می‌شود و کاربر نمی‌تواند نوشته را تنظیم کند.
    left, top = 0, 0
    right, bottom = page_width_px - 1, page_height_px - 1

    dx, dy = int(offset_x_px), int(offset_y_px)
    if clamp:
        # متن کامل باید بماند: عرض عریض‌ترین خط و ارتفاع همهٔ خطوط حساب می‌شود.
        # این‌ها «آفست» هستند، نه مختصات؛ مبدأ (eff_margin) از آن‌ها کم نمی‌شود.
        min_dx = left - eff_margin
        max_dx = right - eff_margin - widest
        min_dy = top - content_top
        max_dy = bottom - content_top - block_h
        # ۱.۴۹.۱ (رفع باگ متن زیاد): وقتی متن پهن‌تر یا بلندتر از صفحه باشد،
        # max_dx < min_dx یا max_dy < min_dy می‌شود. قبلاً dx روی min_dx (گوشهٔ چپ/بالا)
        # قفل می‌شد و جایگاه کاربر کاملاً نادیده گرفته می‌شد! حالا در آن حالت، جایگاه
        # کاربر همچنان اعمال می‌شود (فقط در بازه‌ای محدود می‌شود که متن کامل از صفحه
        # گم نشود: [max_dx, right - eff_margin] و [max_dy, bottom - content_top]).
        if max_dx < min_dx:
            dx = max(max_dx, min(dx, right - eff_margin))
        else:
            dx = max(min_dx, min(dx, max_dx))
        if max_dy < min_dy:
            dy = max(max_dy, min(dy, bottom - content_top))
        else:
            dy = max(min_dy, min(dy, max_dy))

    lines = [(eff_margin + dx, content_top + dy + i * line_step, t)
             for i, t in enumerate(lines_text)]
    return {"lines": lines, "box": box_rect, "font_height": font_height,
            "line_step": line_step, "eff_margin": eff_margin,
            "content_top": content_top, "page_width_px": page_width_px,
            "page_height_px": page_height_px}


def describe_offset_problem(offset_x_mm, offset_y_mm, page_mm, dpi,
                           text=None, font_px=FONT_HEIGHT_PX):
    """اگر آفست محتوا را به لبه/بیرون صفحه ببرد، پیام فارسی برمی‌گرداند؛ وگرنه ``""``.

    چرا؟ مورد۲: برنامه دیگر چیزی را متوقف یا جابه‌جا نمی‌کند — هشدار فقط می‌گوید
    درایور لیبل‌پرینتر ممکن است محتوای بیرون صفحه را «صفحهٔ بعد» بگیرد یا نچاپد.

    text (اختیاری): متن واقعی؛ اگر داده شود، عرض واقعی هم سنجیده می‌شود (دقیق‌تر).
    dpi: تفکیک‌پذیری دستگاه (همان که از درایور خوانده می‌شود).
    """
    if text is not None:
        return _offset_problem_by_text(offset_x_mm, offset_y_mm, page_mm, dpi,
                                       text, font_px)
    try:
        ox, oy = abs(float(offset_x_mm)), abs(float(offset_y_mm))
        w_mm, h_mm = float(page_mm[0]), float(page_mm[1])
        dpi = float(dpi or 0)
    except (TypeError, ValueError, IndexError):
        return ""
    if dpi <= 0 or w_mm <= 0 or h_mm <= 0 or (ox <= 0 and oy <= 0):
        return ""
    off_px = ox * dpi / 25.4
    off_py = oy * dpi / 25.4
    page_w_px = w_mm * dpi / 25.4
    page_h_px = h_mm * dpi / 25.4
    problems = []
    if off_px >= page_w_px / 2:
        problems.append(f"افقی {ox:g}mm نزدیک/بیشتر از نصف عرض {w_mm:g}mm است")
    if off_py >= page_h_px / 2:
        problems.append(f"عمودی {oy:g}mm نزدیک/بیشتر از نصف ارتفاع {h_mm:g}mm است")
    if not problems:
        return ""
    return ("⚠ آفست بزرگ: " + " و ".join(problems) +
            " — محتوا به لبه می‌چسبد؛ در چاپ همان‌طور ارسال می‌شود "
            "(درایور ممکن است نچاپد). آفست را کمتر کنید")


def _offset_problem_by_text(offset_x_mm, offset_y_mm, page_mm, dpi, text, font_px):
    """همان گزارش، ولی با سنجش واقعی: کدام لبه پس می‌زند و چقدر.

    سه حالت دارد:
      ۱) آفست صفر و متن جا می‌شود → ``""``
      ۲) آفست صفر ولی متن از صفحه پهن‌تر است → هشدار «متن بلند است» (تقصیر آفست نیست)
      ۳) آفست غیرصفر که محتوا را به لبه می‌برد → هشدار جهت‌دار با مقدار
    """
    try:
        ox_mm, oy_mm = float(offset_x_mm), float(offset_y_mm)
        w_mm, h_mm = float(page_mm[0]), float(page_mm[1])
        dpi = float(dpi or 0)
    except (TypeError, ValueError, IndexError):
        return ""
    if dpi <= 0 or w_mm <= 0 or h_mm <= 0:
        return ""
    px_per_mm = dpi / 25.4
    page_w_px = int(round(w_mm * px_per_mm))
    page_h_px = int(round(h_mm * px_per_mm))
    off_x_px = int(round(ox_mm * px_per_mm))
    off_y_px = -int(round(oy_mm * px_per_mm))     # مثبت = بالا، مثل کل برنامه
    args = (text, True, page_w_px, page_h_px)
    kw = {"font_height": font_px, "offset_x_px": off_x_px, "offset_y_px": off_y_px}
    raw = _layout_core(*args, clamp=False, **kw)
    safe = _layout_core(*args, clamp=True, **kw)

    if ox_mm == 0 and oy_mm == 0:
        # آفستی در کار نیست؛ اگر متن جا نمی‌شود، تقصیر طول متن است نه آفست
        widest = max((estimate_text_width(t, raw["font_height"])
                      for _x, _y, t in raw["lines"]), default=0)
        if widest > page_w_px or raw["lines"][-1][1] + raw["line_step"] > page_h_px:
            return ("⚠ متن برای این لیبل بلند است (عرض لازم "
                    f"{int(widest)}px از {page_w_px}px صفحه) — فونت را کوچک‌تر "
                    "کنید یا متن را کوتاه‌تر؛ آفست اینجا دخالتی ندارد.")
        return ""

    if raw == safe:                     # آفست کامل اعمال شد؛ چیزی پس نزده
        return ""
    cut_x = safe["lines"][0][0] - raw["lines"][0][0]
    cut_y = safe["lines"][0][1] - raw["lines"][0][1]
    parts = []
    if cut_x:
        side = "چپ" if cut_x > 0 else "راست"
        parts.append(f"افقی {abs(ox_mm):g}mm از لبهٔ {side} بیرون می‌زد "
                     f"({abs(cut_x)}px خارج از صفحه)")
    if cut_y:
        side = "بالا" if cut_y > 0 else "پایین"
        parts.append(f"عمودی {abs(oy_mm):g}mm از لبهٔ {side} بیرون می‌زد "
                     f"({abs(cut_y)}px خارج از صفحه)")
    if not parts:
        return ""
    return ("⚠ آفست " + " و ".join(parts) +
            " — در چاپ همان‌طور ارسال می‌شود؛ درایور ممکن است نچاپد یا "
            "«صفحهٔ بعد» بگیرد. آفست را کمتر کنید یا 0 بگذارید.")


def layout_lines(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                 offset_x_px=0, offset_y_px=0, clamp=False):
    """چیدن خطوط روی صفحه و مستطیل کادر (ریاضی خالص — جدا از GDI برای تست‌پذیری).

    offset_x_px / offset_y_px: شیفت جایگاه چاپ به پیکسل (مثبت = راست/پایین).
    clamp=True (پیش‌فرض، مسیر چاپ): آفست به ناحیهٔ چاپ محدود می‌شود.
    clamp=False (فقط نمایش/تست): آفست کامل اعمال می‌شود تا کاربر ببیند کجا می‌رود.
    خروجی: dict شامل lines (لیست (x, y, text)) و box (x1, y1, x2, y2) یا None.
    """
    core = _layout_core(text, box, page_width_px, page_height_px,
                        margin, font_height, spacing, offset_x_px, offset_y_px,
                        clamp=clamp)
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
        elif ch in "ilI.,:;'!|()[]{}/-–—،»«":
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
                   offset_x_px=0, offset_y_px=0, measure_fn=None, clamp=False):
    """سنجش دقیق خروجی: با این فونت و این جایگاه، متن چقدر کادر/صفحه را پر می‌کند.

    measure_fn: (text) -> width_px؛ اگر None باشد از estimate_text_width با فونت مؤثر استفاده می‌شود
    (در ویندوز، مسیر چاپ GDI واقعی را از GetTextExtent می‌گیرد).
    خروجی: dict با max_line_width، text_block_height، width_ratio (نسبت به ناحیهٔ چاپی)،
    height_ratio، پرچم‌های بیرون‌زدگی، fits (bool) و status ('ok'|'tight'|'overflow').
    """
    # clamp=False (پیش‌فرض): سنجش «اگر آفست کامل اعمال می‌شد چه می‌شد» — ابزار تشخیص بیرون‌زدگی.
    # clamp=True: همان چیدمانی که واقعاً چاپ می‌شود (برای هم‌سو کردن پیش‌نمایش با چاپ).
    core = _layout_core(text, box, page_width_px, page_height_px,
                        margin, font_height, spacing, offset_x_px, offset_y_px,
                        clamp=clamp)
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


def build_custom_devmode(info, width_mm, height_mm):
    """کپیِ DEVMODE با اندازهٔ سفارشی برمی‌گرداند — منطق خالص (بدون ویندوز/ctypes).

    چرا جدا شد؟ در v1.28.4 همین منطق فقط داخل تابع ctypes بود و چون آن مسیر روی
    ویندوزِ مشتری کار نمی‌کرد (`winspool` بارگذاری نمی‌شد)، هیچ تستی هم نمی‌توانست
    درستیِ محاسبهٔ ابعاد را بررسی کند. حالا منطق خالص و تست‌پذیر است.

    ورودی: دیکشنری DEVMODE (از GetPrinter pywin32). خروجی: دیکشنری جدید؛
    ورودی تغییر نمی‌کند. ابعاد خارج از ۵..۳۰۰mm ← ValueError.
    """
    try:
        w = float(width_mm)
        h = float(height_mm)
    except (TypeError, ValueError):
        raise ValueError("ابعاد لیبل باید عدد باشند (میلی‌متر)")
    if not (5 <= w <= 300 and 5 <= h <= 300):
        raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
    dm = dict(info or {})
    dm["PaperSize"] = DMPAPER_USER
    dm["PaperWidth"] = int(round(w * 10))    # دهم میلی‌متر
    dm["PaperHeight"] = int(round(h * 10))
    try:
        dm["Fields"] = int(dm.get("Fields", 0) or 0) | DM_PAPERSIZE | DM_PAPERLENGTH | DM_PAPERWIDTH
    except (TypeError, ValueError):
        dm["Fields"] = DM_PAPERSIZE | DM_PAPERLENGTH | DM_PAPERWIDTH
    return dm


def _patch_printer_devmode(info, width_mm, height_mm):
    """آماده‌سازی DEVMODE واقعی pywin32 یا دیکشنری سازگار برای SetPrinter."""
    if not isinstance(info, dict):
        raise ValueError("اطلاعات پرینتر قابل خواندن نیست")
    result = dict(info)
    current = info.get("pDevMode")
    if isinstance(current, dict) and current:
        patched = build_custom_devmode(current, width_mm, height_mm)
        result["pDevMode"] = patched
    elif current is not None and all(hasattr(current, field) for field in
                                     ("PaperSize", "PaperWidth", "PaperLength", "Fields")):
        values = build_custom_devmode({"Fields": current.Fields}, width_mm, height_mm)
        for field in ("PaperSize", "PaperWidth", "Fields"):
            setattr(current, field, values[field])
        current.PaperLength = values["PaperHeight"]
        patched = current
        result["pDevMode"] = current
    elif any(k in info for k, _, _ in _DM_FIELDS):
        patched = build_custom_devmode(info, width_mm, height_mm)
        result.update(patched)
    else:
        raise ValueError("درایور اطلاعات DEVMODE قابل استفاده ارائه نکرد")
    return result, patched


def _build_custom_devmode_buffer(printer_name, width_mm, height_mm):
    """DEVMODE کاربر را می‌گیرد، ابعاد لیبل را در آن می‌نشاند و آن را **روی خود درایور**
    ذخیره می‌کند؛ سپس هیچ بافری لازم نیست و DC عادی ساخته می‌شود.

    **درس گرفته‌شده (v1.28.5):** نسخهٔ قبلی از ctypes برای بارگذاری مستقیم
    کتابخانهٔ چاپ ویندوز استفاده می‌کرد و روی ویندوز مشتری با
        FileNotFoundError: Could not find module 'winspool'
    شکست می‌خورد — **۱۵۷ بار از ۱۵۷ بار**. نتیجه: اندازهٔ لیبل هرگز اعمال نمی‌شد و
    درایور همیشه فرم ۲۰٫۱۵×۱۰٫۰۸mm را می‌داد، در حالی که لیبل ۱۶×۱۰mm بود.
    حالا با pywin32 (همان مسیری که پنل «تنظیمات درایور» در همین سیستم جواب می‌داد)
    DEVMODE خوانده، اصلاح و با `SetPrinter` روی سطح ۸/۹/۲ نوشته می‌شود — دقیقاً
    همان کاری که `set_custom_paper_size` می‌کند و ثابت شده کار می‌کند.

    خروجی: (devmode, level). در خطا RuntimeError برمی‌گردد تا اندازهٔ اشتباه چاپ نشود.
    """
    if sys.platform != "win32":
        raise RuntimeError("DEVMODE صریح فقط روی ویندوز در دسترس است")
    try:
        w, h = float(width_mm), float(height_mm)
    except (TypeError, ValueError):
        raise ValueError("ابعاد لیبل باید عدد باشند (میلی‌متر)")
    if not (5 <= w <= 300 and 5 <= h <= 300):
        raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
    win32print, _, _ = _load_win32()
    try:
        handle = win32print.OpenPrinter(printer_name)
    except Exception as exc:
        raise RuntimeError(f"باز کردن پرینتر «{printer_name}» ناموفق بود: {exc}")
    try:
        last_error = None
        for level in (8, 9, 2):
            try:
                info = win32print.GetPrinter(handle, level)
            except Exception as exc:
                last_error = exc
                continue
            try:
                info, patched = _patch_printer_devmode(info, w, h)
            except (ValueError, TypeError, AttributeError) as exc:
                last_error = exc
                continue
            try:
                win32print.SetPrinter(handle, level, info, 0)
                debug_log(f"DEVMODE اعمال شد (pywin32، سطح {level}) — لیبل {w:g}×{h:g}mm")
                return patched, level
            except Exception as exc:
                last_error = exc
                continue
        raise RuntimeError(f"ذخیرهٔ DEVMODE روی درایور ناموفق بود: {last_error or 'درایور اطلاعات کافی نداد'}")
    finally:
        win32print.ClosePrinter(handle)


def _create_dc_with_devmode(printer_name, width_mm, height_mm):
    """اندازهٔ لیبل را روی درایور اعمال و سپس DC عادی می‌سازد.

    پس از موفقیت `_build_custom_devmode_buffer`، درایور خودش همان ابعاد را در
    DEVMODE پیش‌فرضِ کاربر دارد؛ بنابراین `CreatePrinterDC` صفحهٔ درست می‌دهد
    (بدون نیاز به بافر خام CreateDCW و بدون ریسک ناسازگاری درایور).

    خروجی: (cdc, keepalive). keepalive برای سازگاری با امضای قبلی نگه داشته شده.
    """
    devmode, level = _build_custom_devmode_buffer(printer_name, width_mm, height_mm)
    _, win32ui, _ = _load_win32()
    cdc = win32ui.CreateDC()
    cdc.CreatePrinterDC(printer_name)
    # راستی‌آزمایی: آیا درایور واقعاً همان اندازه را می‌دهد؟
    try:
        caps = get_physical_caps(printer_name)
        if caps:
            dpi = caps.get("dpi", (0, 0))[0] or PRINT_DPI
            got = caps.get("printable_mm") or (0, 0)
            mismatch = describe_paper_mismatch((width_mm, height_mm), got, dpi)
            if mismatch:
                debug_log(mismatch)
    except Exception:
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
    return cdc, (devmode, level)


def paper_mm_from_devmode(dm):
    """ابعاد کاغذ (میلی‌متر) را از دیکشنری DEVMODE می‌خواند: (عرض, ارتفاع) یا None.

    PaperWidth/PaperHeight در DEVMODE به **دهم میلی‌متر** هستند.
    """
    if not isinstance(dm, dict):
        return None
    try:
        w = float(dm.get("PaperWidth") or 0) / 10.0
        h = float(dm.get("PaperHeight") or 0) / 10.0
    except (TypeError, ValueError):
        return None
    if w <= 1 or h <= 1:      # ۰ یا مقدار نامعتبر ← چیزی برای خواندن نیست
        return None
    return (round(w, 2), round(h, 2))


def paper_mm_from_caps(caps):
    """ابعاد ناحیهٔ چاپی (میلی‌متر) را از خروجی `get_physical_caps` می‌خواند یا None."""
    if not isinstance(caps, dict):
        return None
    try:
        w, h = caps.get("printable_mm") or (0, 0)
        w, h = float(w), float(h)
    except (TypeError, ValueError):
        return None
    if w <= 1 or h <= 1:
        return None
    return (round(w, 2), round(h, 2))


def choose_paper_mm(devmode, caps):
    """بهترین منبع موجود را انتخاب می‌کند: DEVMODE ← GetDeviceCaps ← None.

    «هر چی مربوط به پرینتر هست باید از خودش خوانده شود»: این تابع تضمین می‌کند
    مقدار پیش‌فرض ابعاد لیبل از درایور بیاید، نه از عدد ثابت در کد.
    """
    return paper_mm_from_devmode(devmode) or paper_mm_from_caps(caps)


def detect_paper_mm(printer_name):
    """ابعاد لیبل را مستقیماً از درایور پرینتر می‌خواند — بهترین تلاش، فقط ویندوز.

    خروجی: (عرض, ارتفاع) میلی‌متر یا None. هرگز استثنا نمی‌دهد.
    """
    if sys.platform != "win32" or not printer_name:
        return None
    devmode = None
    try:
        win32print, _, _ = _load_win32()
        handle = win32print.OpenPrinter(printer_name)
        try:
            for level in (8, 9, 2):
                try:
                    info = win32print.GetPrinter(handle, level)
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    continue
                if not isinstance(info, dict):
                    continue
                candidate = info.get("pDevMode")
                if isinstance(candidate, dict) and candidate:
                    devmode = candidate
                    break
                if any(k in info for k, _, _ in _DM_FIELDS):
                    devmode = info
                    break
        finally:
            win32print.ClosePrinter(handle)
    except Exception:
        devmode = None
    try:
        caps = get_physical_caps(printer_name)
    except Exception:
        caps = None
    return choose_paper_mm(devmode, caps)


def describe_paper_mismatch(saved_mm, driver_mm, dpi):
    """ناهم‌خوانی ابعاد تنظیمات با ابعاد واقعی درایور را به پیام فارسی تبدیل می‌کند.

    ورودی: saved_mm=(عرض, ارتفاع) از تنظیمات، driver_mm=(عرض, ارتفاع) از درایور، dpi.
    خروجی: رشتهٔ هشدار (شامل هر دو عدد) یا رشتهٔ خالی اگر داده ناقص/هم‌خوان بود.
    آستانه: ۱ میلی‌متر — کمتر از آن نویز گرد‌کردن است و هشدار نمی‌دهیم.
    """
    try:
        sw, sh = (float(saved_mm[0]), float(saved_mm[1]))
        dw, dh = (float(driver_mm[0]), float(driver_mm[1]))
        dpi = float(dpi or 0)
    except (TypeError, ValueError, IndexError):
        return ""
    if sw <= 0 or sh <= 0 or dw <= 0 or dh <= 0 or dpi <= 0:
        return ""
    diff_w, diff_h = dw - sw, dh - sh
    if abs(diff_w) <= 1.0 and abs(diff_h) <= 1.0:
        return ""
    parts = ["⚠ هشدار: ابعاد لیبل با تنظیمات هم‌خوان نیست —"]
    parts.append(f"تنظیمات {sw:g}×{sh:g}mm ولی درایور {dw:.2f}×{dh:.2f}mm")
    if abs(diff_h) > 1.0:
        parts.append(f"| اختلاف ارتفاع {diff_h:+.2f}mm یعنی هر job همین‌قدر جلو/عقب می‌رود (کاغذ جا می‌ماند)")
    if abs(diff_w) > 1.0:
        parts.append(f"| اختلاف عرض {diff_w:+.2f}mm یعنی محتوا از لبهٔ لیبل بیرون می‌زند")
    parts.append("| «⚙ تنظیمات» را با اندازهٔ واقعی پر کنید، سپس یک‌بار «ذخیره» و یک‌بار کالیبراسیون دستگاه")
    return " ".join(parts)


def _caps_media_mm(caps):
    """رسانهٔ فیزیکی درایور (mm) از خروجی `get_physical_caps` — یا (None, None)."""
    if not isinstance(caps, dict):
        return None, None
    try:
        dpi_x, dpi_y = caps.get("dpi") or (PRINT_DPI, PRINT_DPI)
        dpi_x = float(dpi_x or PRINT_DPI) or PRINT_DPI
        dpi_y = float(dpi_y or PRINT_DPI) or PRINT_DPI
        w_px, h_px = caps.get("physical_px") or (0, 0)
        w = float(w_px) / dpi_x * 25.4
        h = float(h_px) / dpi_y * 25.4
    except (TypeError, ValueError, ZeroDivisionError):
        return None, None
    if not (5 <= w <= 300 and 5 <= h <= 300):
        return None, None
    return w, h


def job_paper_mm(printer_name, want_w_mm=None, want_h_mm=None):
    """ابعاد کاغذی که کار با آن **ارسال** می‌شود: بزرگ‌ترینِ «تنظیمات» و «رسانهٔ درایور».

    چرا (بازخورد صاحب پروژه: «چاپ رو بفرست، مهم نباشه که ابعادش چقدره»): پیش از
    این، ابعاد کار همیشه از تنظیمات گرفته می‌شد. اگر لیبلِ واقعی از عددِ تنظیمات
    بزرگ‌تر بود، هرچه بیرون از عددِ تنظیمات می‌افتاد روی کاغذ **بریده** می‌شد،
    در حالی که خودِ لیبل جا داشت. حالا هیچ بُعدی کوچک‌تر از رسانهٔ درایور ارسال
    نمی‌شود؛ فقط اگر کاربر عددِ بزرگ‌تری در تنظیمات گذاشته باشد، همان بزرگ‌تر
    می‌ماند. هیچ‌جا محتوا کوچک یا جابه‌جا نمی‌شود.
    """
    media_w, media_h = _caps_media_mm(get_physical_caps(printer_name))
    w, h = job_paper_mm_raw(want_w_mm, want_h_mm, media_w, media_h)
    if w is None or h is None:
        return want_w_mm, want_h_mm
    return round(w, 1), round(h, 1)


def printable_page_mm(printer_name, paper_w_mm=None, paper_h_mm=None, caps=None):
    """ناحیهٔ چاپیِ همان صفحه‌ای که کار با آن ارسال می‌شود (mm) — برای خط‌چین پیش‌نمایش.

    قاعده: حاشیهٔ درایور = «رسانهٔ فیزیکی منهای ناحیهٔ چاپی»؛ همان حاشیه از
    ابعاد کار (`job_paper_mm`) کم می‌شود. نتیجه: همان مستطیلی که ویندوز به کار
    می‌دهد، همان هم خط‌چین پیش‌نمایش می‌شود. پیش از این خط‌چین از رسانهٔ درایور
    می‌آمد ولی کار با ابعاد تنظیمات ارسال می‌شد؛ اگر این دو عدد یکی نبودند،
    برش روی کاغذ **جایی جز خط‌چین** اتفاق می‌افتاد.
    """
    if caps is None:
        caps = get_physical_caps(printer_name)
    if not caps:
        return None
    try:
        dpi_x, dpi_y = caps.get("dpi") or (PRINT_DPI, PRINT_DPI)
        dpi_x = float(dpi_x or PRINT_DPI) or PRINT_DPI
        dpi_y = float(dpi_y or PRINT_DPI) or PRINT_DPI
        pr_w, pr_h = caps.get("printable_px") or (0, 0)
        printable_w = float(pr_w) / dpi_x * 25.4
        printable_h = float(pr_h) / dpi_y * 25.4
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if not (2 <= printable_w <= 300 and 2 <= printable_h <= 300):
        return None
    media_w, media_h = _caps_media_mm(caps)
    job_w, job_h = job_paper_mm_raw(paper_w_mm, paper_h_mm, media_w, media_h)
    if job_w is None or job_h is None:
        return sanitize_page_mm(printable_w, printable_h)
    margin_w = max(0.0, (media_w if media_w is not None else job_w) - printable_w)
    margin_h = max(0.0, (media_h if media_h is not None else job_h) - printable_h)
    return sanitize_page_mm(job_w - margin_w, job_h - margin_h)


def sanitize_page_mm(w, h):
    """جفت ابعاد صفحه را در بازهٔ سالم (۵ تا ۳۰۰ میلی‌متر) برمی‌گرداند."""
    return (round(min(300.0, max(5.0, float(w))), 2),
            round(min(300.0, max(5.0, float(h))), 2))


def job_paper_mm_raw(want_w_mm=None, want_h_mm=None, media_w=None, media_h=None):
    """هستهٔ خالصِ `job_paper_mm` (بدون تماس با درایور) — قابل تست مستقیم."""
    def pick(want, media):
        values = []
        for value in (want, media):
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if 5 <= number <= 300:
                values.append(number)
        return max(values) if values else None
    return pick(want_w_mm, media_w), pick(want_h_mm, media_h)


def get_physical_caps(printer_name):
    """ابعاد فیزیکی/ناحیهٔ چاپی را از درایور می‌خواند ← dict یا None (بهترین تلاش، فقط ویندوز)."""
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


def create_label_font(win32ui_module, name, height_px, style=None, escapement=0):
    """ساخت فونتِ لیبل با تلاش‌های سازگار (۱.۴۸.۰) — خروجی: (font, خطاها).

    هر نسخهٔ `text_style.font_specs` جدا امتحان می‌شود تا یک نامِ ناسازگارِ کلید
    باعث نشود کلِ اندازهٔ فونت نادیده گرفته شود. خطاها برای `print_debug.log`
    برگردانده می‌شوند (کاربر باید بتواند ببیند چرا فونت اعمال نشد).
    """
    errors = []
    if win32ui_module is None:
        return None, ["win32ui در دسترس نیست"]
    esc = int(escapement or 0)
    for index, base_spec in enumerate(text_style.font_specs(name, height_px, style)):
        spec = dict(base_spec)
        if esc:
            spec["escapement"] = esc
            spec["orientation"] = esc
        try:
            font = win32ui_module.CreateFont(spec)
        except Exception as exc:      # noqa: BLE001 — هر خطای pywin32 یکسان رفتار می‌کند
            errors.append(f"نسخهٔ {index + 1}: {exc}")
            continue
        if len(errors):
            debug_log("ساخت فونت با نسخهٔ جایگزین موفق شد — "
                      f"اندازه={height_px}px | خطاهای قبلی: " + " | ".join(errors))
        return font, errors
    debug_log("⚠ ساخت فونت ناموفق بود — اندازهٔ فونت اعمال نمی‌شود: " + " | ".join(errors))
    return None, errors


def print_label(printer_name, text, box=False, job_name="ICT Printer",
                offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                paper_width_mm=None, paper_height_mm=None, style=None,
                render_mode="text", elements=None, context=None, shift_mm=None):
    """چاپ خاموش روی پرینتر انتخابی. در صورت خطا استثنا بالا می‌آید (گیرنده در app_core ثبت می‌کند).

    offset_x_mm / offset_y_mm: انحراف جایگاه چاپ برحسب میلی‌متر (مثبت = راست/پایین).
    font_height_px: اندازهٔ فونت چاپ (پیش‌فرض FONT_HEIGHT_PX).
    style: سبک متن (ضخیم/مورب/زیرخط/خط‌خورده) — `text_style.normalize` آن را می‌فهمد:
           ``"bold,italic"`` یا دیکشنری ``{"bold": True, …}``. خالی = متن ساده.
    paper_width_mm / paper_height_mm: اگر داده شود، job با DEVMODE صریح (روش Word/Chromium) ارسال می‌شود.
    render_mode: ``"text"`` (پیش‌فرض) · ``"qr"`` (کد QR) · ``"barcode"`` (بارکد Code 128).
    elements: لیست المان‌های مستقل (طراح چندالمانی ۱.۶۰.۰)؛ در صورت وجود جایگزین بلوک واحد می‌شود.
    هر قدم به‌طور غیرمسدودکننده در print_debug.log ثبت می‌شود.
    """
    try:
        return _print_label_impl(printer_name, text, box, job_name,
                                 offset_x_mm, offset_y_mm, font_height_px,
                                 paper_width_mm, paper_height_mm, style,
                                 render_mode=render_mode, elements=elements,
                                 context=context, shift_mm=shift_mm)
    except Exception:
        debug_log("JOB شکست خورد:\n" + traceback.format_exc())
        raise


def _print_label_impl(printer_name, text, box=False, job_name="ICT Printer",
                      offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                      paper_width_mm=None, paper_height_mm=None, style=None,
                      render_mode="text", elements=None, context=None, shift_mm=None):
    if not printer_name:
        raise RuntimeError("پرینتری انتخاب نشده است")
    # جابه‌جایی کلی چاپ (تنظیمات ← چاپ و ابعاد) — لحظهٔ چاپ به آفست اضافه می‌شود؛
    # متن، المان‌ها و QR/بارکد همه از همین آفست مؤثر استفاده می‌کنند (قانون ۱۳).
    offset_x_mm, offset_y_mm = apply_print_shift(offset_x_mm, offset_y_mm, shift_mm)
    if font_height_px is None:
        font_height_px = FONT_HEIGHT_PX
    else:
        font_height_px = parse_font_px(font_height_px)
    debug_log(f"JOB شروع — پرینتر={printer_name!r} آفست_mm=({offset_x_mm},{offset_y_mm}) فونت={font_height_px}px "
              f"سبک={text_style.to_string(style) or 'ساده'} job={job_name!r}")
    try:
        win32print, win32ui, win32con = _load_win32()

        try:
            default = win32print.GetDefaultPrinter()
        except Exception:
            default = "?"
        if default and default != printer_name:
            debug_log(f"هشدار: پرینتر پیش‌فرض ویندوز «{default}» است ولی به «{printer_name}» ارسال شد")

        # ۱.۶۶.۵۱ (بازخورد صاحب پروژه): برگشتی درایور پیش از ارسال — پرینتر
        # خاموش/آفلاین معمولاً StartDoc را هم قبول می‌کند (اسپولر ویندوز) و کار
        # بی‌صدا در صف می‌ماند؛ بدون این بررسی «چاپ شد» گزارش می‌شد در حالی که
        # چیزی چاپ نشده. حالا کار اصلاً ارسال نمی‌شود و دلیل به فارسی گزارش
        # می‌شود تا کاربر بداند چرا برچسب بیرون نیامده.
        ready, ready_code, ready_reason = check_printer_ready(printer_name)
        if not ready:
            debug_log(f"پرینتر آماده نیست ({ready_code}): {ready_reason}")
            raise PrinterNotReadyError(f"چاپ انجام نشد — {ready_reason}",
                                       code=ready_code)

        hDC = None
        devmode_keepalive = None
        if paper_width_mm is not None and paper_height_mm is not None:
            # ۱.۶۶.۱۲۰: کار هرگز کوچک‌تر از رسانهٔ واقعیِ درایور ارسال نمی‌شود.
            # پیش از این، ابعاد تنظیمات بی‌قید روی درایور نوشته می‌شد؛ اگر لیبلِ
            # واقعی بزرگ‌تر بود، هرچه بیرون از عددِ تنظیمات می‌افتاد روی کاغذ
            # بریده می‌شد در حالی که خودِ لیبل جا داشت.
            job_w_mm, job_h_mm = job_paper_mm(printer_name, paper_width_mm, paper_height_mm)
            if (job_w_mm, job_h_mm) != (paper_width_mm, paper_height_mm):
                debug_log(f"ابعاد کار به اندازهٔ رسانهٔ درایور بزرگ شد — تنظیمات "
                          f"{paper_width_mm}×{paper_height_mm}mm ← کار {job_w_mm}×{job_h_mm}mm")
            paper_width_mm, paper_height_mm = job_w_mm, job_h_mm
            try:
                hDC, devmode_keepalive = _create_dc_with_devmode(printer_name, paper_width_mm, paper_height_mm)
                debug_log(f"CreateDC با DEVMODE صریح موفق — صفحه {paper_width_mm}×{paper_height_mm}mm (روش Word/Chromium)")
            except Exception as exc:
                debug_log("تنظیم ابعاد کاغذ ناموفق بود:\n" + traceback.format_exc())
                raise RuntimeError(f"تنظیم ابعاد لیبل در درایور ناموفق بود: {exc}") from exc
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
        # آفست بیش از نصف صفحه = محتوا به لبه می‌چسبد؛ درایور آن را «صفحهٔ بعد» می‌گیرد
        try:
            warn = describe_offset_problem(offset_x_mm, offset_y_mm,
                                           (page_w_mm, page_h_mm),
                                           hDC.GetDeviceCaps(LOGPIXELSX))
            if warn:
                debug_log(warn)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        # مقایسهٔ ابعاد درایور با تنظیمات (آستانهٔ قدیمی ۴۰۰×۲۰۰ برای لیبل ۱۶×۱۰ مثبت کاذب بود)
        if paper_width_mm is not None and paper_height_mm is not None:
            try:
                got_mm = (page_w / PX_PER_MM, page_h / PX_PER_MM)
                mismatch = describe_paper_mismatch(
                    (paper_width_mm, paper_height_mm), got_mm, PRINT_DPI)
                if mismatch:
                    debug_log(mismatch)
                else:
                    debug_log(f"ابعاد هم‌خوان — تنظیمات {paper_width_mm:g}×{paper_height_mm:g}mm، "
                              f"درایور {got_mm[0]:.2f}×{got_mm[1]:.2f}mm")
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        # ۱.۴۸.۰ (باگ «اندازهٔ فونت کار نمی‌کند»): pywin32 فیلدِ خط‌خورده را با
        # نامِ «strikeOut» می‌شناسد، نه «strikeout»؛ استثنا یعنی font=None و چاپ با
        # فونتِ پیش‌فرضِ DC — یعنی اندازهٔ فونتِ کاربر بی‌اثر. حالا نسخه‌های سازگار
        # یکی‌یکی امتحان می‌شوند و اندازهٔ فونت هرگز از دست نمی‌رود.
        font, _font_errors = create_label_font(win32ui, PRINT_FONT, font_height_px, style)
        mf = None
        if font is not None:
            try:
                hDC.SelectObject(font)
                mf = lambda t: int(hDC.GetTextExtent(t)[0])
            except Exception:
                mf = None
        # ۱.۵۳.۱ (رفع ریشه‌ای قفل شدن جایگاه در چاپ واقعی):
        # قبلاً clamp=True در layout_lines وقتی عرض متن نزدیک به عرض لیبل بود
        # (max_dx ≈ 0)، آفست کاربر (مثلاً X=+8mm) را می‌برید و متن را همیشه در
        # یک جایگاه ثابت چاپ می‌کرد! حالا مختصات دقیقاً عین پیش‌نمایش (clamp=False)
        # محاسبه می‌شود؛ مرز لیبل فقط راهنماست و برش اضافی روی DC اعمال نمی‌شود.
        lay = layout_lines(text, box, page_w, page_h,
                           font_height=font_height_px,
                           offset_x_px=off_x_px, offset_y_px=off_y_px,
                           clamp=False)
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
            import label_elements as _le
            import codes as _codes
            mode = _codes.normalize_mode(render_mode)
            parsed_els = _le.parse_elements(elements) if mode == _codes.MODE_TEXT else []
            if mode == _codes.MODE_TEXT and not parsed_els and _le.has_directives(text):
                parsed_els = _le.parse_template_lines(
                    text, page_h_mm=page_h_mm or 20.0, font_px=font_height_px, style=style)
            if parsed_els:
                dpi_x = 0
                dpi_y = 0
                try:
                    dpi_x = int(hDC.GetDeviceCaps(LOGPIXELSX) or 0)
                    dpi_y = int(hDC.GetDeviceCaps(LOGPIXELSY) or 0)
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    pass
                actual_w_mm = (page_w * 25.4 / dpi_x) if dpi_x > 0 else (page_w_mm or 40.0)
                actual_h_mm = (page_h * 25.4 / dpi_y) if dpi_y > 0 else (page_h_mm or 20.0)
                _le.draw_elements_on_dc(
                    hDC, parsed_els, context, page_w, page_h,
                    actual_w_mm, actual_h_mm,
                    make_font_fn=lambda px, style=None, escapement=0: create_label_font(
                        win32ui, PRINT_FONT, px, style=style, escapement=escapement),
                    offset_x_mm=offset_x_mm, offset_y_mm=offset_y_mm,
                )
            else:
                import codes as _codes
                mode = _codes.normalize_mode(render_mode)
                if mode in (_codes.MODE_QR, _codes.MODE_BARCODE):
                    _codes.draw_code_on_dc(hDC, mode, text, page_w, page_h,
                                           off_x_px=off_x_px, off_y_px=off_y_px)
                else:
                    if font is not None:
                        hDC.SelectObject(font)
                    if lay["box"]:
                        # کادر صرفاً تزئینی است؛ اگر کشیده نشد، خودِ چاپ متن باید انجام شود
                        try:
                            x1, y1, x2, y2 = lay["box"]
                            pen = win32ui.CreatePen(0, 6, 0)  # PS_SOLID, ضخامت ۶
                            prev_pen = hDC.SelectObject(pen)
                            try:
                                hDC.Rectangle(x1, y1, x2, y2)
                            finally:
                                if prev_pen is not None:
                                    hDC.SelectObject(prev_pen)
                        except Exception:
                            logger.debug("exception swallowed (A14)", exc_info=True)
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
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        hDC.DeleteDC()
    # ۱.۶۶.۵۱: برگشتی درایور بعد از ارسال — اگر پرینتر همین‌جا آفلاین/ناموجود
    # شده باشد، کار در صف ویندوز مانده و ممکن است بعداً چاپ شود؛ صریح گزارش
    # می‌شود تا کاربر قبل از تلاش مجدد صف چاپ ویندوز را ببیند (خطر چاپ تکراری).
    ready, ready_code, ready_reason = check_printer_ready(printer_name)
    if not ready and ready_code in ("offline", "unavailable", "error", "paper_out"):
        debug_log(f"برگشتی درایور بعد از ارسال ناموفق ({ready_code}): {ready_reason}")
        raise PrinterNotReadyError(
            f"کار در صف چاپ ویندوز قرار گرفت اما پرینتر چاپ نکرد — {ready_reason}؛ "
            "ممکن است پس از روشن شدن پرینتر چاپ شود — قبل از تلاش مجدد "
            "صف چاپ ویندوز را بررسی کنید", code=ready_code)
    debug_log("JOB پایان یافت (موفق)")



# ۱.۶۶.۹۵: وقتی درایور DEVMODE یا فرم‌ها را از مسیر اولیه نمی‌دهد (مثل POSTEK
# C168/300s)، همان دو API استانداردی که نرم‌افزار خودِ سازنده استفاده می‌کند:
#   * DeviceCapabilities → فهرست کاغذ/لیبل‌های درایور با نام و ابعاد (۰٫۱ میلی‌متر)
#   * DocumentProperties(DM_OUT_BUFFER) → DEVMODE واقعی چاپگر
DC_PAPERS, DC_PAPERSIZE, DC_PAPERNAMES = 2, 3, 16
DM_OUT_BUFFER = 0x00000008


def forms_from_capabilities(names, sizes):
    """(نام‌های کاغذ، اندازه‌ها) از DeviceCapabilities → همان قالب ``format_forms``.

    اندازه‌ها به ۰٫۱ میلی‌متر هستند (همان واحد DEVMODE) و ممکن است کوتاه‌تر از
    فهرست نام‌ها باشند؛ در آن حالت فقط نام نمایش داده می‌شود.
    """
    rows = []
    for index, name in enumerate(names or []):
        size = None
        if sizes and index < len(sizes):
            # DeviceCapabilities اندازه را ۰٫۱ میلی‌متر می‌دهد، ولی Size در
            # EnumForms هزارم میلی‌متر است؛ همان واحد رایج format_forms.
            pair = sizes[index]
            try:
                size = (int(pair[0]) * 100, int(pair[1]) * 100)
            except (TypeError, ValueError, IndexError):
                size = None
        rows.append({"pName": str(name), "Size": size})
    return rows


def devmode_to_dict(devmode):
    """PyDEVMODE (خروجی DocumentProperties) را به دیکشنری قابل خلاصه‌سازی تبدیل می‌کند."""
    if devmode is None:
        return {}
    if isinstance(devmode, dict):
        return dict(devmode)
    out = {}
    for key, _label, _kind in _DM_FIELDS:
        try:
            value = getattr(devmode, key)
        except AttributeError:
            continue
        if value is not None:
            out[key] = value
    return out


def _forms_from_device_capabilities(win32print, printer_name, handle):
    """فهرست کاغذ/لیبل‌ها از DeviceCapabilities (مسیر دوم خواندن فرم‌ها)."""
    info = win32print.GetPrinter(handle, 2)
    port = ""
    if isinstance(info, dict):
        port = info.get("pPortName") or ""
    names = win32print.DeviceCapabilities(printer_name, port, DC_PAPERNAMES)
    sizes = win32print.DeviceCapabilities(printer_name, port, DC_PAPERSIZE)
    return forms_from_capabilities(names, sizes)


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
                logger.debug("exception swallowed (A14)", exc_info=True)
                continue
            if not isinstance(info, dict):
                continue
            dm = info.get("pDevMode")
            if isinstance(dm, dict) and dm:
                return summarize_devmode(dm)
            if any(k in info for k, _, _ in _DM_FIELDS):
                return summarize_devmode(info)
        # مسیر دوم: DEVMODE واقعی چاپگر از DocumentProperties
        try:
            devmode = win32print.DocumentProperties(0, handle, printer_name, None,
                                                    DM_OUT_BUFFER)
            rows = summarize_devmode(devmode_to_dict(devmode))
            if rows:
                return rows
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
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
        # مسیر اول: EnumForms (pywin32 فقط هندل پرینتر را می‌گیرد).
        try:
            rows = format_forms(win32print.EnumForms(handle))
            if rows:
                return rows
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
        # مسیر دوم: فهرست کاغذ/لیبل‌های درایور از DeviceCapabilities — این همان
        # لیستی است که نرم‌افزار خودِ سازنده نشان می‌دهد (درایورهای POSTEK
        # معمولاً EnumForms را پشتیبانی نمی‌کنند).
        try:
            rows = format_forms(_forms_from_device_capabilities(win32print, printer_name,
                                                                handle))
            if rows:
                return rows
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
        # هیچ‌کدام جواب نداد: فهرست خالی (کادر «منبع فرمی گزارش نشد» می‌ماند،
        # نه پیام قرمز و گنگِ «ناموفق بود: 0»).
        return []
    finally:
        win32print.ClosePrinter(handle)


def _print_ui_entry(switch, printer_name):
    """اجرای rundll32 printui.dll (ویندوز) — /e ترجیحات چاپ، /p خصوصیات، /k صفحهٔ تست."""
    try:
        subprocess.Popen(["rundll32.exe", "printui.dll,PrintUIEntry", switch, "/n", printer_name])
    except Exception as exc:
        raise RuntimeError(f"باز کردن پنجرهٔ ویندوز ناموفق بود: {exc}")


def _open_document(path):
    """فایل را با برنامهٔ پیش‌فرض سیستم باز می‌کند (ویندوز: startfile؛ مک: open؛ لینوکس: xdg-open)."""
    if sys.platform == "win32":
        os.startfile(path)          # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def open_log_file(path=None):
    """`print_debug.log` را برای دیدن باز می‌کند؛ اگر فایل نبود، پوشه‌اش را باز می‌کند.

    خروجی: مسیر فایل (اگر باز شد) یا None (اگر فقط پوشه باز شد).
    """
    target = str(path or debug_log_path())
    if os.path.isfile(target):
        _open_document(target)
        return target
    open_folder(os.path.dirname(target))
    return None


def open_folder(path):
    """پوشه را در پنجرهٔ فایل‌منیجر سیستم باز می‌کند و همان مسیر را برمی‌گرداند.

    ویندوز ← `os.startfile` (همان Explorer)؛ مک ← `open`؛ لینوکس ← `xdg-open`.
    مسیر خالی/ناموجود ← `RuntimeError` با پیام فارسی (رابط آن را در نوار وضعیت نشان می‌دهد).
    """
    clean = str(path or "").strip()
    if not clean:
        raise RuntimeError("اول یک پوشه انتخاب کنید (هنوز مسیری خالی است)")
    if not os.path.isdir(clean):
        raise RuntimeError(f"پوشه پیدا نشد: {clean}")
    try:
        if sys.platform == "win32":
            os.startfile(clean)          # noqa: S606 — تنها راه استاندارد Explorer
        elif sys.platform == "darwin":
            subprocess.Popen(["open", clean])
        else:
            subprocess.Popen(["xdg-open", clean])
    except Exception as exc:
        raise RuntimeError(f"باز کردن پوشه ناموفق بود: {exc}")
    return clean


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
                logger.debug("exception swallowed (A14)", exc_info=True)
                continue
            try:
                info, _patched = _patch_printer_devmode(info, width_mm, height_mm)
            except (ValueError, TypeError, AttributeError):
                continue
            try:
                win32print.SetPrinter(handle, level, info, 0)
                return level
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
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
