# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تولید برداری QR Code و بارکد خطی Code 128 (برای چاپ GDI و پیش‌نمایش SVG)
# Version: 1.58.0
# -------------------------------------------------------------------
"""تولید ماتریس QR Code (با segno) و میله‌های بارکد خطی Code 128B (پایتون خالص).

هر دو خروجی برداری هستند:
  - در چاپ واقعی ویندوز (GDI) با `FillSolidRect` به‌صورت پیکسل‌های تیز و سیاه خالص
    کشیده می‌شوند تا روی لیبل کوچک (مثل ۱۶×۱۰mm در ۳۰۰ DPI) خوانایی عالی داشته باشند.
  - در پنجرهٔ «پیش‌نمایش و جایگاه» به صورت SVG دقیق نمایش داده می‌شوند.
"""
from urllib.parse import quote

MODE_TEXT = "text"
MODE_QR = "qr"
MODE_BARCODE = "barcode"
VALID_MODES = (MODE_TEXT, MODE_QR, MODE_BARCODE)

MODE_LABELS = {
    MODE_TEXT: "متن",
    MODE_QR: "QR Code",
    MODE_BARCODE: "بارکد Code 128",
}


def normalize_mode(value):
    raw = str(value or "").strip().lower()
    return raw if raw in VALID_MODES else MODE_TEXT


# جدول الگوهای استاندارد Code 128 (۱۰۷ کد: ۰ تا ۱۰۶)
_C128_PATTERNS = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
]


def code128_modules(text):
    """رشتهٔ ASCII چاپی را به لیست 0/1 میله‌های Code 128B تبدیل می‌کند.

    خروجی: (modules_list, warning_message)
    """
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("متن بارکد خالی است.")
    warn = ""
    if "\n" in raw:
        raw = raw.splitlines()[0].strip()
        warn = "بارکد خطی تک‌خطی است؛ فقط خط اول کدگذاری شد."
    codes = [104]  # Start Code B
    for ch in raw:
        o = ord(ch)
        if 32 <= o <= 126:
            codes.append(o - 32)
        else:
            raise ValueError("بارکد Code 128 فقط حروف/اعداد انگلیسی و نمادهای ASCII را پشتیبانی می‌کند؛ برای متن فارسی از QR Code استفاده کنید.")
    checksum = codes[0]
    for idx, val in enumerate(codes[1:], start=1):
        checksum += idx * val
    codes.append(checksum % 103)
    codes.append(106)  # Stop

    modules = []
    for code in codes:
        pat = _C128_PATTERNS[code]
        is_bar = True
        for digit in pat:
            modules.extend([1 if is_bar else 0] * int(digit))
            is_bar = not is_bar
    if len(raw) > 16 and not warn:
        warn = "طول بارکد زیاد است؛ روی لیبل کوچک ممکن است QR Code خواناتر باشد."
    return modules, warn


def qr_matrix(text):
    """متن را به ماتریس دوبعدی 0/1 از QR Code تبدیل می‌کند (با segno).

    خروجی: (matrix, warning_message)
    """
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("متن QR خالی است.")
    try:
        import segno
    except ImportError as exc:
        raise RuntimeError("کتابخانهٔ segno نصب نیست (pip install segno).") from exc
    qr = segno.make(raw, error="m", micro=False)
    matrix = [[int(cell) for cell in row] for row in qr.matrix]
    warn = ""
    if len(matrix) > 33:
        warn = "تراکم QR بالاست؛ روی لیبل خیلی کوچک متن را کوتاه‌تر کنید."
    return matrix, warn


def render_svg_data_uri(mode, text):
    """خروجی SVG (data URI) برای نمایش زنده در پنجرهٔ «پیش‌نمایش و جایگاه»."""
    mode = normalize_mode(mode)
    if mode == MODE_QR:
        matrix, warn = qr_matrix(text)
        n = len(matrix)
        rects = []
        for r, row in enumerate(matrix):
            for c, val in enumerate(row):
                if val:
                    rects.append(f'<rect x="{c}" y="{r}" width="1" height="1"/>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" '
               f'shape-rendering="crispEdges" fill="#000">{"".join(rects)}</svg>')
        return "data:image/svg+xml;utf8," + quote(svg), warn
    if mode == MODE_BARCODE:
        modules, warn = code128_modules(text)
        w = len(modules)
        rects = []
        i = 0
        while i < w:
            if modules[i]:
                start = i
                while i < w and modules[i]:
                    i += 1
                rects.append(f'<rect x="{start}" y="0" width="{i - start}" height="40"/>')
            else:
                i += 1
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 40" '
               f'preserveAspectRatio="none" shape-rendering="crispEdges" fill="#000">'
               f'{"".join(rects)}</svg>')
        return "data:image/svg+xml;utf8," + quote(svg), warn
    return "", ""


def draw_code_on_dc(hDC, mode, text, page_w, page_h, off_x_px=0, off_y_px=0):
    """رسم برداری تیز QR Code یا بارکد Code 128 روی DC پرینتر ویندوز (GDI)."""
    mode = normalize_mode(mode)
    if mode == MODE_QR:
        matrix, _ = qr_matrix(text)
        n = len(matrix)
        target = max(n, int(min(page_w, page_h) * 0.86))
        cell = max(1, target // n)
        size = cell * n
        x0 = (page_w - size) // 2 + int(off_x_px)
        y0 = (page_h - size) // 2 + int(off_y_px)
        for r, row in enumerate(matrix):
            y = y0 + r * cell
            for c, val in enumerate(row):
                if val:
                    x = x0 + c * cell
                    hDC.FillSolidRect((x, y, x + cell, y + cell), 0)
        return
    if mode == MODE_BARCODE:
        modules, _ = code128_modules(text)
        n = len(modules)
        avail_w = max(n, int(page_w * 0.90))
        bar_w = max(1, avail_w // n)
        total_w = bar_w * n
        bar_h = max(12, int(page_h * 0.68))
        x0 = (page_w - total_w) // 2 + int(off_x_px)
        y0 = (page_h - bar_h) // 2 + int(off_y_px)
        i = 0
        while i < n:
            if modules[i]:
                start = i
                while i < n and modules[i]:
                    i += 1
                hDC.FillSolidRect((x0 + start * bar_w, y0, x0 + i * bar_w, y0 + bar_h), 0)
            else:
                i += 1


def draw_code_in_rect(hDC, mode, text, x0, y0, w_px, h_px, rotation=0):
    """رسم QR Code یا بارکد Code 128 داخل مستطیل مشخص (برای طراح چندالمانی ۱.۶۰.۰)."""
    mode = normalize_mode(mode)
    w_px = max(8, int(w_px))
    h_px = max(8, int(h_px))
    rot = int(rotation or 0) % 360
    if mode == MODE_QR:
        matrix, _ = qr_matrix(text)
        n = len(matrix)
        cell = max(1, min(w_px, h_px) // n)
        size = cell * n
        ox = int(x0) + (w_px - size) // 2
        oy = int(y0) + (h_px - size) // 2
        for r, row in enumerate(matrix):
            y = oy + r * cell
            for c, val in enumerate(row):
                if val:
                    x = ox + c * cell
                    hDC.FillSolidRect((x, y, x + cell, y + cell), 0)
        return
    if mode == MODE_BARCODE:
        modules, _ = code128_modules(text)
        n = len(modules)
        vertical = rot in (90, 270)
        if vertical:
            bar_h = max(1, h_px // n)
            total_h = bar_h * n
            ox = int(x0)
            oy = int(y0) + (h_px - total_h) // 2
            i = 0
            while i < n:
                if modules[i]:
                    start = i
                    while i < n and modules[i]:
                        i += 1
                    hDC.FillSolidRect((ox, oy + start * bar_h, ox + w_px, oy + i * bar_h), 0)
                else:
                    i += 1
        else:
            bar_w = max(1, w_px // n)
            total_w = bar_w * n
            ox = int(x0) + (w_px - total_w) // 2
            oy = int(y0)
            i = 0
            while i < n:
                if modules[i]:
                    start = i
                    while i < n and modules[i]:
                        i += 1
                    hDC.FillSolidRect((ox + start * bar_w, oy, ox + i * bar_w, oy + h_px), 0)
                else:
                    i += 1

