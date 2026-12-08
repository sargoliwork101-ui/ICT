# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط چاپ ویندوز (win32print/GDI) — آفلاین؛ فقط روی ویندوز با pywin32
# Version: 1.6.0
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


def layout_lines(text, box, page_width_px, page_height_px,
                 margin=PAGE_MARGIN_PX, font_height=FONT_HEIGHT_PX, spacing=LINE_SPACING_PX,
                 offset_x_px=0, offset_y_px=0):
    """چیدن خطوط روی صفحه و مستطیل کادر (ریاضی خالص — جدا از GDI برای تست‌پذیری).

    offset_x_px / offset_y_px: شیفت جایگاه چاپ به پیکسل (مثبت = راست/پایین).
    خروجی: dict شامل lines (لیست (x, y, text)) و box (x1, y1, x2, y2) یا None.
    """
    lines_text = str(text).splitlines() or [""]
    line_step = font_height + spacing
    content_top = margin + (line_step if box else 0) + 10
    lines = [(margin + offset_x_px, content_top + offset_y_px + i * line_step, t)
             for i, t in enumerate(lines_text)]
    box_rect = None
    if box:
        height = line_step * (len(lines_text) + 1) + 30
        box_rect = (margin + offset_x_px, margin + offset_y_px,
                    page_width_px - margin + offset_x_px, margin + height + offset_y_px)
    return {"lines": lines, "box": box_rect}


def print_label(printer_name, text, box=False, job_name="ICT Printer",
                offset_x_mm=0.0, offset_y_mm=0.0):
    """چاپ خاموش روی پرینتر انتخابی. در صورت خطا استثنا بالا می‌آید (گیرنده در app_core ثبت می‌کند).

    offset_x_mm / offset_y_mm: انحراف جایگاه چاپ برحسب میلی‌متر (مثبت = راست/پایین).
    """
    if not printer_name:
        raise RuntimeError("پرینتری انتخاب نشده است")
    win32print, win32ui, win32con = _load_win32()

    hDC = win32ui.CreateDC()
    hDC.CreatePrinterDC(printer_name)
    try:
        HORZRES, VERTRES = 8, 10
        HORZSIZE, VERTSIZE = 4, 6
        page_w = hDC.GetDeviceCaps(HORZRES)
        page_h = hDC.GetDeviceCaps(VERTRES)
        try:
            page_w_mm = hDC.GetDeviceCaps(HORZSIZE)
            page_h_mm = hDC.GetDeviceCaps(VERTSIZE)
            off_x_px = int(round(float(offset_x_mm) * page_w / page_w_mm)) if page_w_mm else 0
            off_y_px = int(round(float(offset_y_mm) * page_h / page_h_mm)) if page_h_mm else 0
        except Exception:
            off_x_px = off_y_px = 0
        lay = layout_lines(text, box, page_w, page_h,
                           offset_x_px=off_x_px, offset_y_px=off_y_px)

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
    print(f"در حال چاپ تست روی: {name} — جایگاه X={off_x}mm Y={off_y}mm")
    try:
        print_label(name, "ICT Printer SELF-TEST\nچاپ آزمایشی موفق بود", box=True,
                    offset_x_mm=off_x, offset_y_mm=off_y)
        print("✅ دستور چاپ ارسال شد؛ کاغذ را بررسی کنید.")
    except Exception as exc:
        print(f"❌ خطای چاپ: {exc}")
        sys.exit(1)
