# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط چاپ ویندوز (win32print/GDI) — آفلاین؛ فقط روی ویندوز با pywin32
# Version: 1.0.0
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
        try:
            font = win32ui.CreateFont({"name": "Tahoma", "height": -FONT_HEIGHT_PX,
                                       "weight": 700, "quality": 1})
            hDC.SelectObject(font)
            if lay["box"]:
                x1, y1, x2, y2 = lay["box"]
                pen = win32ui.CreatePen(0, 6, 0)
                hDC.SelectObject(pen)
                hDC.SelectStockObject(win32con.NULL_BRUSH)
                hDC.Rectangle(x1, y1, x2, y2)
            for x, y, line in lay["lines"]:
                hDC.TextOut(x, y, line)
        finally:
            hDC.EndPage()
        hDC.EndDoc()
    finally:
        hDC.DeleteDC()
