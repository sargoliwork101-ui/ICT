# -------------------------------------------------------------------
# Project: ICT Printer
# Module: طراح لیبل چندالمانی (متن افقی/عمودی + QR + بارکد مستقل روی یک لیبل)
# Version: 1.60.0
# -------------------------------------------------------------------
"""مدل داده، پیش‌نمایش و چاپ چندالمانی روی لیبل (طرح ۱).

هر المان می‌تواند مستقل از بقیه در جایگاه (x_mm, y_mm)، زاویه (0/90/180/270)،
نوع (text / qr / barcode) و اندازهٔ خودش قرار بگیرد.
قرارداد مختصات:
  - (x_mm=0, y_mm=0) = مرکز لیبل
  - x_mm مثبت = راست · y_mm مثبت = بالا (هماهنگ با کل برنامه)
"""
import json
import os

import codes
import templates_text
import text_style

VALID_TYPES = ("text", "qr", "barcode")
VALID_ROTATIONS = (0, 90, 180, 270)


import logging

logger = logging.getLogger(__name__)

def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _int(value, default=0):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return int(default)


def normalize_element(raw, index=1):
    """یک دیکشنری المان را نرمال و ایمن می‌کند."""
    item = raw if isinstance(raw, dict) else {}
    el_type = str(item.get("type") or "text").strip().lower()
    if el_type not in VALID_TYPES:
        el_type = "text"
    rot = _int(item.get("rotation"), 0) % 360
    if rot not in VALID_ROTATIONS:
        rot = min(VALID_ROTATIONS, key=lambda r: abs(r - rot))
    el_id = str(item.get("id") or f"el_{index}").strip() or f"el_{index}"
    return {
        "id": el_id,
        "type": el_type,
        "text": str(item.get("text") if item.get("text") is not None else "{serial}"),
        "x_mm": round(_num(item.get("x_mm"), 0.0), 2),
        "y_mm": round(_num(item.get("y_mm"), 0.0), 2),
        "w_mm": round(max(3.0, _num(item.get("w_mm"), 12.0)), 2),
        "h_mm": round(max(3.0, _num(item.get("h_mm"), 12.0 if el_type == "qr" else 8.0)), 2),
        "font_px": max(8, min(400, _int(item.get("font_px"), 32))),
        "style": text_style.to_string(item.get("style") or ""),
        "style_override": item.get("style_override") is True,
        "rotation": rot,
    }


def parse_elements(raw):
    """JSON رشته یا لیست پایتونی را به لیست نرمال‌شدهٔ المان‌ها تبدیل می‌کند."""
    if not raw:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            data = json.loads(text)
        except Exception:
            return []
    elif isinstance(raw, (list, tuple)):
        data = raw
    else:
        return []
    if not isinstance(data, list):
        return []
    return [normalize_element(item, idx + 1) for idx, item in enumerate(data)]


def serialize_elements(elements):
    """لیست المان‌ها را برای ذخیره در kv به JSON فشرده تبدیل می‌کند."""
    cleaned = parse_elements(elements)
    if not cleaned:
        return ""
    return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))


def render_element_text(template, context=None):
    """متغیرهای {serial}, {date}, {USER}, ... را در متن المان جایگذاری می‌کند."""
    if not context:
        return str(template or "")
    try:
        return templates_text.render_template(str(template or ""), context)
    except Exception:
        return str(template or "")


def apply_label_style(elements, style):
    """سبک کادر را روی همهٔ متن‌ها اعمال می‌کند، بدون دست‌کاری دادهٔ اصلی."""
    if isinstance(elements, str):
        try:
            elements = json.loads(elements)
        except (ValueError, TypeError):
            return []
    if not isinstance(elements, (list, tuple)):
        return []
    result = []
    for item in elements:
        if not isinstance(item, dict):
            continue
        copy = dict(item)
        if style is not None and not copy.get("style_override") and str(copy.get("type") or "text").lower() == "text":
            value = text_style.to_string(style)
            if text_style.to_string(copy.get("style")) != value:
                copy["style"] = value
        result.append(copy)
    return result


def preview_elements(elements, context=None):
    """المان‌ها را همراه با متن جایگذاری‌شده و SVG آمادهٔ نمایش در UI برمی‌گرداند."""
    items = parse_elements(elements)
    out = []
    for el in items:
        rendered = render_element_text(el["text"], context)
        code_svg, code_warn = "", ""
        if el["type"] in ("qr", "barcode"):
            try:
                code_svg, code_warn = codes.render_svg_data_uri(el["type"], rendered)
            except Exception as exc:
                code_warn = str(exc)
        out.append({
            **el,
            "rendered_text": rendered,
            "style_css": text_style.to_css(el["style"]),
            "code_svg": code_svg,
            "code_warn": code_warn,
        })
    return out


def _load_pil_font(size_px, style=None):
    """بارگذاری فونت TrueType برای رندر یکپارچهٔ لیبل (ویندوز و لینوکس)."""
    from PIL import ImageFont
    size_px = max(8, int(round(size_px or 24)))
    is_bold = bool(style and "bold" in str(style).lower())
    candidates = []
    # فونت محلی Vazirmatn همراه برنامه
    ui_fonts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Assets", "fonts")
    if is_bold:
        candidates.append(os.path.join(ui_fonts, "Vazirmatn-Bold.ttf"))
    candidates.extend([
        os.path.join(ui_fonts, "Vazirmatn-Regular.ttf"),
        os.path.join(ui_fonts, "Vazirmatn-Medium.ttf"),
        r"C:\Windows\Fonts\tahomabd.ttf" if is_bold else r"C:\Windows\Fonts\tahoma.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if is_bold else r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if is_bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ])
    for path in candidates:
        if path and os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size_px)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                continue
    return ImageFont.load_default()


def render_elements_image(elements, context, page_w, page_h, page_w_mm, page_h_mm,
                          offset_x_mm=0.0, offset_y_mm=0.0, bounds=None):
    """رندر همهٔ المان‌ها (متن افقی/عمودی + QR + بارکد) روی یک تصویر واحد (WYSIWYG ۱۰۰٪)."""
    from PIL import Image, ImageDraw
    page_w = max(16, int(round(page_w)))
    page_h = max(16, int(round(page_h)))
    left, top, right, bottom = bounds or (0, 0, page_w, page_h)
    _check_bitmap_size(right - left, bottom - top)
    canvas = Image.new("RGB", (right - left, bottom - top), (255, 255, 255))
    items = parse_elements(elements)
    px_per_mm_x = (page_w / float(page_w_mm)) if page_w_mm else 8.0
    px_per_mm_y = (page_h / float(page_h_mm)) if page_h_mm else 8.0

    for el in items:
        rendered = render_element_text(el["text"], context)
        if not rendered.strip():
            continue
        cx = int(round(page_w / 2.0 + (el["x_mm"] + float(offset_x_mm or 0.0)) * px_per_mm_x))
        cy = int(round(page_h / 2.0 - (el["y_mm"] + float(offset_y_mm or 0.0)) * px_per_mm_y))
        cx -= left
        cy -= top
        rot = int(el["rotation"]) % 360

        if el["type"] in ("qr", "barcode"):
            w_px = max(8, int(round(el["w_mm"] * px_per_mm_x)))
            h_px = max(8, int(round(el["h_mm"] * px_per_mm_y)))
            if el["type"] == "qr":
                mat, _warn = codes.qr_matrix(rendered)
            else:
                mods, _warn = codes.code128_modules(rendered)
                mat = [mods] if mods else None
            if not mat:
                continue
            rows = len(mat)
            cols = len(mat[0])
            small = Image.new("1", (cols, rows), 1)
            px = small.load()
            for r, row in enumerate(mat):
                for c, val in enumerate(row):
                    if val:
                        px[c, r] = 0
            code_img = small.resize((w_px, h_px), Image.Resampling.NEAREST).convert("RGB")
            if rot:
                code_img = code_img.rotate(rot, expand=True, fillcolor=(255, 255, 255))
            canvas.paste(code_img, (cx - code_img.width // 2, cy - code_img.height // 2),
                         code_img.convert("L").point(lambda pixel: 255 - pixel))
            continue

        font = _load_pil_font(el["font_px"], style=el["style"])
        probe = ImageDraw.Draw(canvas)
        bbox = probe.multiline_textbbox((0, 0), rendered, font=font, align="center")
        tw = max(1, bbox[2] - bbox[0])
        th = max(1, bbox[3] - bbox[1])
        pad = 4
        txt_img = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (255, 255, 255, 0))
        td = ImageDraw.Draw(txt_img)
        td.multiline_text((pad - bbox[0], pad - bbox[1]), rendered, fill=(0, 0, 0, 255),
                          font=font, align="center")
        flags = text_style.normalize(el["style"])
        line_width = max(1, round(el["font_px"] / 18))
        if flags["underline"]:
            y = min(txt_img.height - 1, pad + th + 1)
            td.line((pad, y, pad + tw, y), fill=(0, 0, 0, 255), width=line_width)
        if flags["strike"]:
            y = pad + th // 2
            td.line((pad, y, pad + tw, y), fill=(0, 0, 0, 255), width=line_width)
        if flags["italic"]:
            shear = 0.2
            extra = int(round(txt_img.height * shear))
            txt_img = txt_img.transform(
                (txt_img.width + extra, txt_img.height), Image.Transform.AFFINE,
                (1, shear, -extra, 0, 1, 0), resample=Image.Resampling.BICUBIC)
        if rot:
            txt_img = txt_img.rotate(rot, expand=True)
        canvas.paste(txt_img, (cx - txt_img.width // 2, cy - txt_img.height // 2), txt_img)

    return canvas


# حدِ صریح برای جلوگیری از ساخت تصویر بی‌کران؛ خطا بهتر از حذف خاموش محتواست.
_MAX_BITMAP_SIDE = 8192
_MAX_BITMAP_PIXELS = 32_000_000


def _check_bitmap_size(width, height):
    if (width <= 0 or height <= 0 or width > _MAX_BITMAP_SIDE or height > _MAX_BITMAP_SIDE
            or width * height > _MAX_BITMAP_PIXELS):
        raise ValueError("ابعاد محتوای چاپ بیش از حد مجاز است؛ اندازه یا فاصلهٔ المان‌ها را کم کنید.")


def render_elements_for_print(elements, context, page_w, page_h, page_w_mm, page_h_mm,
                              offset_x_mm=0.0, offset_y_mm=0.0):
    """بوم محدودِ شامل کل المان‌ها؛ مختصات خروجی نسبت به مبدأ درایور است."""
    from PIL import Image, ImageDraw
    page_w = max(16, int(round(page_w)))
    page_h = max(16, int(round(page_h)))
    px_x = page_w / float(page_w_mm) if page_w_mm else 8.0
    px_y = page_h / float(page_h_mm) if page_h_mm else 8.0
    left, top, right, bottom = 0, 0, page_w, page_h
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for el in parse_elements(elements):
        text = render_element_text(el["text"], context)
        if not text.strip():
            continue
        cx = int(round(page_w / 2 + (el["x_mm"] + float(offset_x_mm or 0)) * px_x))
        cy = int(round(page_h / 2 - (el["y_mm"] + float(offset_y_mm or 0)) * px_y))
        if el["type"] in ("qr", "barcode"):
            width = max(8, int(round(el["w_mm"] * px_x)))
            height = max(8, int(round(el["h_mm"] * px_y)))
        else:
            font = _load_pil_font(el["font_px"], style=el["style"])
            bbox = probe.multiline_textbbox((0, 0), text, font=font, align="center")
            width = max(1, bbox[2] - bbox[0]) + 8
            height = max(1, bbox[3] - bbox[1]) + 8
            if text_style.normalize(el["style"])["italic"]:
                width += int(round(height * 0.2))
        _check_bitmap_size(width, height)
        if el["rotation"] in (90, 270):
            width, height = height, width
        x, y = cx - width // 2, cy - height // 2
        left, top = min(left, x), min(top, y)
        right, bottom = max(right, x + width), max(bottom, y + height)
        _check_bitmap_size(right - left, bottom - top)
    image = render_elements_image(elements, context, page_w, page_h, page_w_mm, page_h_mm,
                                  offset_x_mm=offset_x_mm, offset_y_mm=offset_y_mm,
                                  bounds=(left, top, right, bottom))
    return image, left, top


def draw_elements_on_dc(hDC, elements, context, page_w, page_h, page_w_mm, page_h_mm,
                        make_font_fn=None, offset_x_mm=0.0, offset_y_mm=0.0):
    """رسم همهٔ المان‌ها به صورت یک تصویر واحد روی DC پرینتر ویندوز (۱۰۰٪ تضمینی و بدون خطای فونت چرخیده)."""
    if hasattr(hDC, "GetHandleOutput"):
        from PIL import ImageWin
        img, left, top = render_elements_for_print(
            elements, context, page_w, page_h, page_w_mm, page_h_mm,
            offset_x_mm=offset_x_mm, offset_y_mm=offset_y_mm,
        )
        dib = ImageWin.Dib(img)
        dib.draw(hDC.GetHandleOutput(), (left, top, left + img.width, top + img.height))
        return

    # مسیر GDI برای DCهای فاقد دستهٔ تصویری (از جمله تست‌های شبیه‌سازی‌شده)
    items = parse_elements(elements)
    px_per_mm_x = (page_w / float(page_w_mm)) if page_w_mm else 8.0
    px_per_mm_y = (page_h / float(page_h_mm)) if page_h_mm else 8.0

    for el in items:
        rendered = render_element_text(el["text"], context)
        if not rendered.strip():
            continue
        cx = int(round(page_w / 2.0 + (el["x_mm"] + float(offset_x_mm or 0.0)) * px_per_mm_x))
        cy = int(round(page_h / 2.0 - (el["y_mm"] + float(offset_y_mm or 0.0)) * px_per_mm_y))
        rot = el["rotation"]

        if el["type"] in ("qr", "barcode"):
            w_px = max(8, int(round(el["w_mm"] * px_per_mm_x)))
            h_px = max(8, int(round(el["h_mm"] * px_per_mm_y)))
            codes.draw_code_in_rect(
                hDC, el["type"], rendered,
                cx - w_px // 2, cy - h_px // 2, w_px, h_px, rotation=rot,
            )
            continue

        # المان متنی (با پشتیبانی چرخش ۰/۹۰/۱۸۰/۲۷۰ درجه از طریق GDI escapement)
        font = None
        previous_font = None
        if make_font_fn is not None:
            font, _errs = make_font_fn(el["font_px"], style=el["style"], escapement=rot * 10)
            if font is not None:
                previous_font = hDC.SelectObject(font)
        try:
            lines = rendered.splitlines() or [rendered]
            step = max(8, int(round(el["font_px"] * 1.15)))
            for idx, line in enumerate(lines):
                if rot == 90:
                    tx = cx + idx * step
                    ty = cy
                elif rot == 270:
                    tx = cx - idx * step
                    ty = cy
                elif rot == 180:
                    tx = cx
                    ty = cy - idx * step
                else:
                    tx = cx
                    ty = cy + idx * step
                hDC.TextOut(int(tx), int(ty), line)
        finally:
            # ۱.۶۶.۱۴۴: فونت هر المان متنی قبلاً هرگز آزاد نمی‌شد و دستگیرهٔ GDI
            # در هر چاپ نشت می‌کرد. اول فونت قبلی (stock) برمی‌گردد، بعد فونت حذف می‌شود
            # (GDI اجازهٔ حذف فونتِ انتخاب‌شده را نمی‌دهد). خروجی تغییری نمی‌کند.
            if font is not None:
                if previous_font is not None:
                    hDC.SelectObject(previous_font)
                try:
                    font.DeleteObject()
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)


# ------------------------------------------------------------ ۱.۶۲.۰: دستورات متنی QR{...} / BARCODE{...} / R{90}
import re

_ROT_RE = re.compile(r"\bR\{\s*(-?\d+)\s*\}", re.IGNORECASE)
_CODE_PREFIX_RE = re.compile(r"\b(QR|BARCODE|BC)\{", re.IGNORECASE)


def _extract_braced(text, prefix_re):
    """محتوای داخل `QR{...}` یا `BARCODE{...}` را با شمارش آکولادهای تو در تو استخراج می‌کند."""
    match = prefix_re.search(text)
    if not match:
        return None, None, text
    tag = match.group(1).upper()
    start = match.end()  # درست بعد از '{'
    depth = 1
    i = start
    while i < len(text) and depth > 0:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    if depth != 0:
        return None, None, text
    inner = text[start:i - 1].strip()
    el_type = "qr" if tag == "QR" else "barcode"
    return el_type, inner, (text[:match.start()] + text[i:]).strip()


def has_directives(text):
    """آیا در متن الگو دستوری مثل QR{...}، BARCODE{...} یا R{90} وجود دارد؟"""
    s = str(text or "")
    return bool(_ROT_RE.search(s) or _CODE_PREFIX_RE.search(s))


def parse_line_directive(line):
    """یک خط متن را به `(type, content, rotation)` تجزیه می‌کند."""
    s = str(line or "").strip()
    rot = 0
    rm = _ROT_RE.search(s)
    if rm:
        rot = _int(rm.group(1), 0) % 360
        if rot not in VALID_ROTATIONS:
            rot = min(VALID_ROTATIONS, key=lambda r: abs(r - rot))
        s = (s[:rm.start()] + " " + s[rm.end():]).strip()
    el_type, inner, _rest = _extract_braced(s, _CODE_PREFIX_RE)
    if el_type:
        return el_type, inner, rot
    return "text", s, rot


def _template_units(text):
    """خطوط مستقل؛ خط‌های درون QR یا بارکد جزئی از همان دستور هستند."""
    lines = str(text or "").splitlines()
    result = []
    physical_index = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        start = physical_index
        unit = line
        end = i
        if _CODE_PREFIX_RE.search(line):
            while _extract_braced(unit, _CODE_PREFIX_RE)[0] is None and end + 1 < len(lines):
                end += 1
                unit += "\n" + lines[end]
            if _extract_braced(unit, _CODE_PREFIX_RE)[0] is None:
                end, unit = i, line
        physical_index += sum(bool(part.strip()) for part in lines[i:end + 1])
        result.append((unit.strip(), start))
        i = end + 1
    return result


def split_template_units(text):
    return [unit for unit, _ in _template_units(text)]


def parse_template_lines(text, page_h_mm=20.0, font_px=32, style=""):
    """هر خط متن را (با پشتیبانی QR{...}، BARCODE{...} و R{90}) به لیست المان مستقل تبدیل می‌کند."""
    raw_lines = split_template_units(text)
    if not raw_lines:
        return []
    n = len(raw_lines)
    step = min((float(page_h_mm or 20.0) * 0.72) / (n - 1), 6.0) if n > 1 else 0.0
    start_y = ((n - 1) * step) / 2.0
    out = []
    for i, raw in enumerate(raw_lines):
        el_type, content, rot = parse_line_directive(raw)
        out.append(normalize_element({
            "id": f"line_{i + 1}",
            "type": el_type,
            "text": content,
            "x_mm": 0.0,
            "y_mm": round(start_y - i * step, 2),
            "w_mm": 12.0 if el_type == "qr" else 18.0,
            "h_mm": 12.0 if el_type == "qr" else 7.0,
            "font_px": font_px or 32,
            "style": style or "",
            "rotation": rot,
        }, i + 1))
    return out



def link_template_elements(elements, template):
    """همگام‌سازی متن خطوط تبدیل‌شده، بدون تغییر هندسه یا المان مستقل."""
    items = parse_elements(elements)
    units = _template_units(template)
    lines = [unit for unit, _ in units]
    physical_count = sum(bool(line.strip()) for line in str(template or "").splitlines())
    positions = {start: index for index, (_, start) in enumerate(units)}
    linked_indexes = []
    for item in items:
        match = re.fullmatch(r"line_(\d+)|el_\d+_(\d+)", item["id"])
        if match:
            linked_indexes.append(int(match.group(1)) - 1 if match.group(1) else int(match.group(2)))
    legacy = (physical_count > len(lines) and sorted(linked_indexes) == list(range(physical_count)))
    linked = []
    indexes = set()
    found_link = False
    for item in items:
        match = re.fullmatch(r"line_(\d+)|el_\d+_(\d+)", item["id"])
        if not match:
            linked.append(item)
            continue
        found_link = True
        index = int(match.group(1)) - 1 if match.group(1) else int(match.group(2))
        if legacy:
            if index not in positions:
                continue
            index = positions[index]
            item["id"] = f"line_{index + 1}"
        if index < 0 or index >= len(lines):
            continue
        kind, text, rotation = parse_line_directive(lines[index])
        # نوع انتخاب‌شده در طراح را وقتی محتوا عوض نشده حفظ می‌کنیم؛
        # دستور صریح یا محتوای تازه اما باید به نوع متن فعلی وفادار باشد.
        if legacy or kind != "text" or item["text"] != text:
            item["type"] = kind
        if _ROT_RE.search(lines[index]):
            item["rotation"] = rotation
        item["text"] = text
        indexes.add(index)
        linked.append(item)
    if found_link:
        defaults = parse_template_lines(template)
        for index, item in enumerate(defaults):
            if index not in indexes:
                linked.append(item)
    return linked
