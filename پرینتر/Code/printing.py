# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط چاپ ویندوز (win32print/GDI) — آفلاین؛ فقط روی ویندوز با pywin32
# Version: 1.5.0
# -------------------------------------------------------------------
# نکته: این ماژول روی سیستم‌های غیر ویندوزی هم import می‌شود (تست‌ها آنلایمنت مسیر چاپ واقعی را لمس نمی‌کنند).

PAGE_MARGIN_PX = 48
FONT_HEIGHT_PX = 34
LINE_SPACING_PX = 12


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


def get_printer_info(printer_name):
    """اطلاعات پرینتر (level 2) را برمی‌گرداند: نام، پورت، درایور، مکان و… — روی ویندوز."""
    win32print, _, _ = _load_win32()
    try:
        handle = win32print.OpenPrinter(printer_name)
        try:
            info = win32print.GetPrinter(handle, 2)
            keys = ("pPrinterName", "pShareName", "pPortName",
                    "pDriverName", "pLocation", "pComment", "pServerName",
                    "pPrintProcessor", "pDatatype",
                    "Status", "Attributes", "DefaultPriority")
            out = {}
            for k in keys:
                v = info.get(k) if info else ""
                # مقادیر غیرمتنی (status/attributes) را رشته کن تا آمادهٔ نمایش باشند
                out[k] = v if isinstance(v, str) else ("" if v is None else str(v))
            return out
        finally:
            win32print.ClosePrinter(handle)
    except Exception as exc:
        raise RuntimeError(f"خواندن اطلاعات پرینتر ناموفق بود: {exc}")


def set_printer_location(printer_name, location):
    """فیلد Location پرینتر را عوض می‌کند (نیازمند دسترسی کافی، معمولاً ادمین ویندوز)."""
    win32print, _, _ = _load_win32()
    location = (location or "").strip()
    try:
        handle = win32print.OpenPrinter(printer_name)
        try:
            info = win32print.GetPrinter(handle, 2)
            if not info:
                raise RuntimeError("اطلاعات پرینتر خوانده نشد")
            info = dict(info)
            info["pLocation"] = location
            win32print.SetPrinter(handle, 2, info, 0)
        finally:
            win32print.ClosePrinter(handle)
    except Exception as exc:
        raise RuntimeError(
            f"تنظیم مکان پرینتر ناموفق بود (ممکن است به دسترسی ادمین ویندوز نیاز داشته باشید): {exc}")


def get_default_printer():
    try:
        win32print, _, _ = _load_win32()
        return win32print.GetDefaultPrinter()
    except Exception:
        return ""


def layout_lines(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX):
    """چیدن خطوط روی صفحه و مستطیل کادر (ریاضی خالص — جدا از GDI برای تست‌پذیری).

    خروجی: dict شامل lines (لیست (x, y, text)) و box (x1, y1, x2, y2) یا None.
    """
    lines_text = str(text).splitlines() or [""]
    line_step = font_height + spacing
    content_top = margin + (line_step if box else 0) + 10
    lines = [(margin, content_top + i * line_step, t) for i, t in enumerate(lines_text)]
    box_rect = None
    if box:
        height = line_step * (len(lines_text) + 1) + 30
        box_rect = (margin, margin, page_width_px - margin, margin + height)
    return {"lines": lines, "box": box_rect}


def print_label(printer_name, text, box=False, job_name="ICT Printer"):
    """چاپ خاموش روی پرینتر انتخابی. در صورت خطا استثنا بالا می‌آید (گیرنده در app_core ثبت می‌کند)."""
    if not printer_name:
        raise RuntimeError("پرینتری انتخاب نشده است")
    win32print, win32ui, win32con = _load_win32()

    hDC = win32ui.CreateDC()
    hDC.CreatePrinterDC(printer_name)
    try:
        HORZRES, VERTRES = 8, 10
        page_w = hDC.GetDeviceCaps(HORZRES)
        page_h = hDC.GetDeviceCaps(VERTRES)
        lay = layout_lines(text, box, page_w, page_h)

        hDC.StartDoc(job_name)
        hDC.StartPage()
        font = None
        pen = None
        try:
            font = win32ui.CreateFont({"name": "Tahoma", "height": -FONT_HEIGHT_PX,
                                       "weight": 700, "quality": 1})
            hDC.SelectObject(font)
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


# -------------------------------------------------------------------
# سلف‌تست چاپ از خط فرمان:  python Code\printing.py "POSTEK C168/200S"
# -------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    name = sys.argv[1] if len(sys.argv) > 1 else (get_default_printer() or "")
    if not name:
        print("پرینتری مشخص نشده و پیش‌فرضی هم یافت نشد.")
        sys.exit(2)
    print(f"در حال چاپ تست روی: {name}")
    try:
        print_label(name, "ICT Printer SELF-TEST\nچاپ آزمایشی موفق بود", box=True)
        print("✅ دستور چاپ ارسال شد؛ کاغذ را بررسی کنید.")
    except Exception as exc:
        print(f"❌ خطای چاپ: {exc}")
        sys.exit(1)
