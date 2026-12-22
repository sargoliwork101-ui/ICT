# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل پیش‌نمایش جایگاه چاپ برای رابط HTML — بدون tkinter، بدون پرینتر واقعی
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان هندسه و همان محدودیت‌های `printer_app.open_position_preview`.

هیچ محاسبه‌ای این‌جا بازنویسی نشده است: ابعاد صفحهٔ سفید از `preview_canvas_mm`،
بازهٔ راهنما (بدون اعمال خودکار — مورد۲) از **خود متن** با `offset_room_for_text`، چیدمان واقعی با `measure_layout`
و گام‌های صفحه‌کلید با `nudge_offset` می‌آیند. پل فقط خروجی را به میلی‌متر برمی‌گرداند
تا رابط HTML آن را بکشد؛ جاوااسکریپت هیچ هندسه‌ای حساب نمی‌کند.

قرارداد مختصات: X مثبت = راست، Y مثبت = **بالا** (مثل کل برنامه).
"""
import printing
import text_style
import templates_text

FALLBACK_PAPER_MM = (40.0, 30.0)     # آخرین چاره، فقط برای نمایش
PREVIEW_PX_PER_MM = 8                # ۲۰۳dpi ≈ ۸ نقطه بر میلی‌متر (همان Tk)
NUDGE_MM = 0.5                       # گام معمول صفحه‌کلید
NUDGE_FINE_MM = 0.25                 # با Ctrl = نصف گام
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


WITNESS_KIND = "witness"


def _kind(value):
    """نوع کادر: «pass» · «fail» · «witness» (برگهٔ یک کد شاهد)."""
    text = str(value or "").strip().lower()
    return text if text in ("pass", "fail", WITNESS_KIND) else "pass"


def _number(value):
    """رشته/عدد ورودی → float؛ ارقام فارسی و ممیز فارسی/کاما پذیرفته می‌شوند."""
    if isinstance(value, bool):
        raise ValueError("مقدار نامعتبر است")
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value).strip().translate(_DIGIT_MAP).replace("٫", ".").replace("٬", "").replace(",", ".")
    return float(raw)


def _pair(x, y):
    """(x, y) یا None اگر یکی از دو مقدار نامعتبر باشد."""
    try:
        return _number(x), _number(y)
    except (TypeError, ValueError):
        return None


class PositionBridge:
    """پیش‌نمایش، ثبت و جابه‌جایی جایگاه چاپ هر کادر (PASS / FAIL جدا)."""

    def __init__(self, main_bridge, printer_module=None, witness_bridge=None):
        self.main = main_bridge
        # ماژول چاپ تزریقی است تا «چاپ همین» بدون پرینتر واقعی هم تست شود
        self.printer_module = printer_module or printing
        # ۱.۴۳.۰: برگهٔ «کد شاهد» هم از همین هندسه استفاده می‌کند (بدون منطق تکراری)
        self.witness = witness_bridge
        self._repeat = None        # آخرین گام صفحه‌کلید: (kind, direction, x, y)

    # ------------------------------------------------------------ هندسه
    def _paper_mm(self):
        """ابعاد لیبل: تنظیم ذخیره‌شده ← خودِ درایور ← ۴۰×۳۰ (فقط نمایشی)."""
        history = self.main.history
        try:
            width = _number(history.get_kv("paper_w_mm", ""))
            height = _number(history.get_kv("paper_h_mm", ""))
            if not (5 <= width <= 300 and 5 <= height <= 300):
                width = height = 0.0
        except (TypeError, ValueError):
            width = height = 0.0
        if not width or not height:
            try:
                detected = printing.detect_paper_mm((self.main.printer or "").strip())
            except Exception:
                detected = None
            width, height = (detected if detected else (0.0, 0.0))
        if not (5 <= width <= 300 and 5 <= height <= 300):
            width, height = FALLBACK_PAPER_MM
        return float(width), float(height)

    def _geometry(self):
        history = self.main.history
        paper_w, paper_h = self._paper_mm()
        canvas_w, canvas_h = printing.preview_canvas_mm(
            paper_w, paper_h,
            history.get_kv("preview_canvas_w_mm", ""),
            history.get_kv("preview_canvas_h_mm", ""))
        printer = (self.main.printer or "").strip()
        try:
            caps = printing.get_physical_caps(printer) if printer else None
        except Exception:
            caps = None
        physical = None
        using_driver_area = False
        if caps:
            try:
                dpi_x, dpi_y = caps.get("dpi") or (203, 203)
                dpi_x, dpi_y = dpi_x or 203, dpi_y or 203
                printable_px = caps["printable_px"]
                dev_w = max(1, int(printable_px[0]))
                dev_h = max(1, int(printable_px[1]))
                page_w_mm = max(2.0, printable_px[0] / dpi_x * 25.4)
                page_h_mm = max(2.0, printable_px[1] / dpi_y * 25.4)
                # ۱.۶۶.۱۲۰: خط‌چین باید همان ناحیه‌ای باشد که کار با آن ارسال
                # می‌شود. `printing.job_paper_mm` ابعاد کار را (بزرگ‌ترینِ تنظیمات
                # و رسانهٔ درایور) تعیین می‌کند؛ این‌جا همان را با حاشیهٔ درایور
                # به ناحیهٔ چاپی تبدیل می‌کنیم تا خط‌چین و برشِ واقعی یکی شوند.
                page_mm = printing.printable_page_mm(printer, paper_w, paper_h, caps=caps)
                if page_mm:
                    page_w_mm, page_h_mm = page_mm
                    dev_w = max(1, int(round(page_w_mm * dpi_x / 25.4)))
                    dev_h = max(1, int(round(page_h_mm * dpi_y / 25.4)))
                physical = {
                    "x_mm": round(-caps["physical_offset_px"][0] / dpi_x * 25.4, 2),
                    "y_mm": round(-caps["physical_offset_px"][1] / dpi_y * 25.4, 2),
                    "w_mm": round(caps["physical_px"][0] / dpi_x * 25.4, 2),
                    "h_mm": round(caps["physical_px"][1] / dpi_y * 25.4, 2),
                }
                using_driver_area = True
            except Exception:
                physical = None
                using_driver_area = False
        if not using_driver_area:
            dev_w = max(1, int(round(paper_w * PREVIEW_PX_PER_MM)))
            dev_h = max(1, int(round(paper_h * PREVIEW_PX_PER_MM)))
            page_w_mm, page_h_mm = paper_w, paper_h
        return {
            "paper_w_mm": paper_w, "paper_h_mm": paper_h,
            "canvas_w_mm": canvas_w, "canvas_h_mm": canvas_h,
            "page_w_mm": round(page_w_mm, 2), "page_h_mm": round(page_h_mm, 2),
            "dev_w": dev_w, "dev_h": dev_h,
            "using_driver_area": using_driver_area, "physical": physical,
        }

    def _sample_text(self, kind, template=None):
        """متن نمونهٔ همان کادر (قالب ذخیره‌شده یا متن پیش‌نمایشِ ذخیره‌نشده)."""
        if template is None:
            template = self.main._templates()[kind]
        _status, context = self.main._sample_context(kind)
        context = dict(context)
        # مثل چاپ واقعی: اگر کد کاربر خالی باشد، نام کاربری روی لیبل می‌نشیند
        context["user"] = context.get("user") or context.get("username") or ""
        return templates_text.render_template(template or "", context)

    def _room(self, kind, text, font_px, geo, box=None):
        """بازهٔ مجاز آفست از روی **خود متن** (نه ابعاد لیبل)."""
        measured = printing.measure_layout(text, kind == "pass" if box is None else bool(box),
                                           geo["dev_w"], geo["dev_h"],
                                           font_height=font_px, clamp=False)
        lines = measured.get("lines") or []
        dev_per_mm = geo["dev_w"] / geo["page_w_mm"]
        if lines:
            x0 = min(line[0] for line in lines)
            y0 = min(line[1] for line in lines)
            box_w = max(line[0] + line[3] for line in lines) - x0
        else:
            x0 = y0 = box_w = 0.0
        box_h = float(measured.get("text_block_height") or measured.get("font_height") or 0)
        dev_per_mm_y = geo["dev_h"] / geo["page_h_mm"]
        return printing.offset_room_for_text(
            geo["paper_w_mm"], geo["paper_h_mm"], geo["canvas_w_mm"], geo["canvas_h_mm"],
            text_w_mm=box_w / dev_per_mm, text_h_mm=box_h / dev_per_mm_y,
            text_x_mm=x0 / dev_per_mm, text_y_mm=y0 / dev_per_mm_y)

    def _font_override(self, font_px):
        """فونتِ روی صفحهٔ کاربر → عدد معتبر؛ خالی = «خودکار» (None)؛ نامعتبر = استثنا."""
        raw = str("" if font_px is None else font_px).strip()
        if not raw:
            return None
        return printing.parse_font_px(raw)

    def _sheet(self, kind, template=None, sample_id=None, code="", font_px=None, style=None):
        """اطلاعات مشترک هدف: متن، فونت، آفست ذخیره‌شده، «کادر دارد؟» و برچسب.

        برای برگهٔ شاهد (کد) متن/فونت/آفست از همان ردیف می‌آید؛ برای PASS/FAIL مثل قبل.
        `font_px` (۱.۴۳.۱) فونتِ همان لحظهٔ روی صفحه است: اگر داده شود، جای فونت ذخیره‌شده
        می‌نشیند تا «چاپ = آنچه می‌بینی» برای اندازهٔ فونت هم درست باشد.
        خروجی None یعنی کد شاهد پیدا نشد.
        """
        override = self._font_override(font_px)
        if kind == WITNESS_KIND:
            if self.witness is None:
                return None
            sample = self.witness.find_sample(sample_id, code)
            if sample is None:
                return None
            return {
                "text": self.witness.sheet_text(sample, template),
                "font_px": override if override is not None else self.witness.sheet_font(sample),
                # ۱.۴۵.۰: سبکِ روی صفحه (اگر آمده باشد) وگرنه ذخیره‌شدهٔ همان کد
                "style": (text_style.to_string(style) if style is not None
                          else text_style.to_string(sample.get("style"))),
                "saved": (printing.parse_offset(sample.get("offset_x_mm")),
                          printing.parse_offset(sample.get("offset_y_mm"))),
                "box": False,
                "label": f"کد شاهد {sample.get('code', '')}",
                "sample": sample,
            }
        return {
            "text": self._sample_text(kind, template),
            "font_px": (override if override is not None else
                        printing.resolve_font_px(self.main._fonts()[kind],
                                                 self.main._default_font_px())),
            "style": (text_style.to_string(style) if style is not None
                      else self.main._styles()[kind]),
            "saved": self.main._offsets()[kind],
            "box": kind == "pass",
            "label": kind.upper(),
            "sample": None,
        }

    # ------------------------------------------------------------ پیش‌نمایش
    def _build(self, kind, x=None, y=None, template=None, sample_id=None, code="",
               font_px=None, style=None, render_mode=None):
        sheet = self._sheet(kind, template, sample_id, code, font_px, style)
        if sheet is None:
            return {"ok": False, "kind": kind, "message": "این کد شاهد پیدا نشد."}
        geo = self._geometry()
        text = sheet["text"]
        font_px_effective = sheet["font_px"]
        box = sheet["box"]
        room = self._room(kind, text, font_px_effective, geo, box=box)
        saved = sheet["saved"]
        wanted = _pair(x, y)
        if wanted is None:
            try:
                offset_x = float(saved[0])
            except (TypeError, ValueError):
                offset_x = 0.0
            try:
                offset_y = float(saved[1])
            except (TypeError, ValueError):
                offset_y = 0.0
        else:
            offset_x, offset_y = wanted
        # مورد۲/§۲۰۰: بدون clamp خودکار — کادر خط‌چین فقط راهنماست؛ جای واقعی
        # همانی است که کاربر کشیده/ثبت کرده و چاپ همان را می‌فرستد. بیرون‌بودن
        # با مقایسهٔ raw/printed پایین‌تر پرچم می‌شود (off_page / خطوط قرمز).

        dev_per_mm = geo["dev_w"] / geo["page_w_mm"]
        dev_per_mm_y = geo["dev_h"] / geo["page_h_mm"]
        # جابه‌جایی کلی چاپ (۱.۶۶.۵۳): خطوط و پرچم‌ها روی مقدار **مؤثر**
        # (آفست + جابه‌جایی) سنجیده می‌شوند تا پیش‌نمایش همانی را نشان دهد که
        # چاپ می‌نشیند (قانون ۱۳)؛ data["offset"] خالص می‌ماند تا ذخیره/درگ
        # جابه‌جایی را جمع نزند و «صفر کردن» کامل برگردد.
        shift = printing.print_shift(self.main.history.get_kv)
        eff_x = offset_x + shift[0]
        eff_y = offset_y + shift[1]
        args = (text, box, geo["dev_w"], geo["dev_h"])
        kwargs = {"font_height": font_px_effective,
                  "offset_x_px": int(round(eff_x * dev_per_mm)),
                  "offset_y_px": -int(round(eff_y * dev_per_mm_y))}      # +Y = بالا
        raw = printing.measure_layout(*args, clamp=False, **kwargs)
        printed = printing.measure_layout(*args, clamp=True, **kwargs)
        off_page = (raw["lines"] != printed["lines"]) or bool(
            raw["off_left"] or raw["off_right"] or raw["off_top"] or raw["off_bottom"])
        lines = [{
            "x_mm": round(px / dev_per_mm, 3),
            "y_mm": round(py / dev_per_mm_y, 3),
            "w_mm": round(pw / dev_per_mm, 3),
            "text": line_text,
            # بیرون از محدودهٔ درایور، چاپ فیزیکی ممکن است محدود شود.
            "ok": bool(px >= 0 and px + pw <= geo["dev_w"] and py >= 0 and py < geo["dev_h"]),
        } for px, py, line_text, pw in raw["lines"]]
        rmode = "text"
        if kind in ("pass", "fail"):
            rmode = render_mode if render_mode is not None else (self.main.history.get_kv(f"{kind}_render_mode", "text") or "text")
        elif kind == WITNESS_KIND:
            rmode = render_mode if render_mode is not None else ((sheet["sample"] or {}).get("render_mode") or "text")
        if rmode not in ("text", "qr", "barcode"):
            raise ValueError("نوع چاپ نامعتبر است")
        code_svg, code_warn = "", ""
        if rmode in ("qr", "barcode"):
            try:
                import codes as _codes
                code_svg, code_warn = _codes.render_svg_data_uri(rmode, sheet["text"])
            except Exception as exc:
                code_warn = str(exc)
        elements_preview = []
        if kind in ("pass", "fail"):
            import label_elements as _le
            raw_els = self.main.history.get_kv(f"{kind}_elements", "") or ""
            _st, _ctx = self.main._sample_context(kind)
            source_template = template if template is not None else self.main._templates()[kind]
            if raw_els.strip():
                linked = _le.link_template_elements(raw_els, source_template)
                elements_preview = _le.preview_elements(
                    _le.apply_label_style(linked, sheet["style"]), _ctx)
            elif _le.has_directives(source_template):
                auto_els = _le.parse_template_lines(
                    source_template, page_h_mm=geo["page_h_mm"],
                    font_px=font_px_effective, style=sheet["style"])
                elements_preview = _le.preview_elements(auto_els, _ctx)
        if kind == WITNESS_KIND:
            import label_elements as _le
            import witness_bridge as _wb
            sample = sheet["sample"]
            source = sample.get("template", "") if template is None else template
            ctx = self.witness._context(sample)
            raw_els = sample.get("elements") or ""
            if raw_els:
                elements_preview = _wb.preview_layout(sample, ctx, source, style=sheet["style"])
            elif _le.has_directives(source):
                raw_auto = _le.parse_template_lines(source, page_h_mm=geo["page_h_mm"],
                                                    font_px=font_px_effective, style=sheet["style"])
                elements_preview = _wb.preview_layout(sample, ctx, source, raw_auto, sheet["style"])
        # Whole-label QR/barcode overrides independent element layout in printing.
        if rmode in ("qr", "barcode"):
            elements_preview = []
        data = {
            "ok": True,
            "message": "",
            "kind": kind,
            "label": sheet["label"],
            "offset": [offset_x, offset_y],
            "print_shift": [shift[0], shift[1]],
            "room": list(room),
            "lines": lines,
            "render_mode": rmode,
            "code_svg": code_svg,
            "code_warn": code_warn,
            "elements": elements_preview,
            "font_mm": round(raw["font_height"] / dev_per_mm_y, 3),
            "font_px": font_px_effective,
            # ۱.۴۵.۰: سبک متن — هم رشته و هم CSS آمادهٔ رابط
            "style": sheet["style"],
            "style_flags": text_style.normalize(sheet["style"]),
            "style_css": text_style.to_css(sheet["style"]),
            "style_text": text_style.label(sheet["style"]),
            "line_step_mm": round(raw["line_step"] / dev_per_mm_y, 3),
            "off_page": off_page,
            **geo,
        }
        sample = sheet["sample"]
        if sample is not None:
            data["sample_code"] = sample.get("code", "")
            data["sample_id"] = sample.get("id")
        return data

    def preview(self, kind, x=None, y=None, template=None, sample_id=None, code="",
                font_px=None, style=None, render_mode=None):
        """چیدمان متن با آفست (x, y) و فونتِ روی صفحه؛ خالی = ذخیره‌شدهٔ همان کادر."""
        self._repeat = None
        try:
            return self._build(_kind(kind), x, y, template, sample_id, code, font_px, style, render_mode)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "kind": _kind(kind), "message": f"فونت: {exc}"}

    # ------------------------------------------------------------ ثبت
    def commit(self, kind, x=None, y=None, sample_id=None, code="", font_px=None,
               style=None, render_mode=None, copies=None):
        """ثبت جایگاه (و اگر داده شود، فونت و سبکِ) همان کادر — فقط برای همان کادر."""
        kind = _kind(kind)
        try:
            count = printing.parse_copies(copies) if copies is not None else None
            data = self._build(kind, x, y, None, sample_id, code, font_px, style, render_mode)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "kind": kind, "message": f"فونت: {exc}"}
        if not data.get("ok"):
            return data
        offset_x, offset_y = data["offset"]
        if kind == WITNESS_KIND:
            result = self.witness.set_offsets(sample_id, code, offset_x, offset_y)
            self._repeat = None
            if not result.get("ok"):
                return {"ok": False, "kind": kind, "message": result.get("message", "")}
            data["saved"] = True
            data["sample"] = result.get("sample")
            data["message"] = result.get("message", "")
            if style is not None:        # ۱.۴۵.۰: سبک هم مالِ همین کد است
                style_result = self.witness.set_style(sample_id, code, style)
                if style_result.get("ok"):
                    data["sample"] = style_result.get("sample") or data.get("sample")
                    data["style_saved"] = True
                    data["message"] = (f"{data.get('message', '')} · "
                                       f"{style_result.get('message', '')}").strip(" ·")
            if font_px is not None:      # ۱.۴۳.۱: فونت هم مالِ همین کد است
                font_result = self.witness.set_font(sample_id, code, font_px)
                if not font_result.get("ok"):
                    data["message"] = font_result.get("message", "")
                    data["font_saved"] = False
                    return data
                data["sample"] = font_result.get("sample") or data["sample"]
                data["font_saved"] = True
                data["message"] = f"{data['message']} · {font_result.get('message', '')}".strip(" ·")
            if render_mode is not None:
                mode_result = self.witness.store.update_render_mode(sample_id, code, render_mode)
                if not mode_result.get("ok"):
                    return {"ok": False, "kind": kind, "message": mode_result.get("message", "")}
                data["sample"] = mode_result.get("sample")
            if count is not None:
                copy_result = self.witness.store.update_copies(sample_id, code, count)
                if not copy_result.get("ok"):
                    return {"ok": False, "kind": kind, "message": copy_result.get("message", "")}
                data["sample"] = copy_result["sample"]
            return data
        if count is not None:
            self.main.history.set_kv(f"{kind}_copies", str(count))
        if render_mode is not None:
            self.main.history.set_kv(f"{kind}_render_mode", render_mode)
        self.main.history.set_kv(f"offset_{kind}_x_mm", f"{offset_x:g}")
        self.main.history.set_kv(f"offset_{kind}_y_mm", f"{offset_y:g}")
        self._repeat = None
        data["saved"] = True
        data["message"] = (f"جایگاه {kind.upper()} در برنامه ثبت شد: "
                           f"X={offset_x:g}mm Y={offset_y:g}mm")
        if style is not None:            # ۱.۴۵.۰: سبکِ همان کادر، همان لحظه
            style_result = self.main.save_templates({f"{kind}_style": style})
            if style_result.get("ok", True):
                data["style_saved"] = True
                data["style"] = text_style.to_string(style)
                data["message"] = (f"{data['message']} · "
                                   f"سبک {kind.upper()}: {text_style.label(style)}").strip(" ·")
        if font_px is not None:          # ۱.۴۳.۱: فونتِ همان کادر، همان لحظه
            font_result = self.main.save_templates({f"{kind}_font_px": font_px})
            if not font_result.get("ok", True):
                data["message"] = font_result.get("message", "")
                data["font_saved"] = False
                return data
            data["font_saved"] = True
            data["font_px"] = data.get("font_px")
            data["message"] = f"{data['message']} · فونت {kind.upper()}: {font_px or 'خودکار'}"
        return data

    # ------------------------------------------------------------ چاپ بدون ذخیره
    def print_current(self, kind, x=None, y=None, template=None, sample_id=None, code="",
                      font_px=None, style=None, elements=None, render_mode=None, copies=None):
        """«چاپ همین»: همان چیزی که روی صفحه است چاپ می‌شود و **هیچ چیز ذخیره نمی‌شود**.

        درخواست صاحب پروژه (۱.۴۲.۰): «چاپ هم باید چاپ کنه در همین صفحه بمونه و
        هیچیو ذخیره نکنه». پس نه جایگاه در دیتابیس می‌نشیند، نه رویدادی در تاریخچه.
        """
        kind = _kind(kind)
        try:
            count = printing.parse_copies(copies) if copies is not None else None
            data = self._build(kind, x, y, template, sample_id, code, font_px, style, render_mode)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "kind": kind, "message": f"فونت: {exc}"}
        if not data.get("ok"):
            return data
        if kind == WITNESS_KIND:
            # همان «چاپ برگه» ولی با متن/جایگاهِ روی صفحه — و بدون ثبت هیچ تغییری
            result = self.witness.print_sheet(sample_id, code, template=template,
                                              offset=tuple(data["offset"]),
                                              font_px=font_px, style=data.get("style"), elements=elements, render_mode=render_mode, copies=count)
            self._repeat = None
            result.setdefault("kind", kind)
            result["offset"] = list(data["offset"])
            return result
        printer = (self.main.printer or "").strip()
        if not printer:
            return {"ok": False, "kind": kind, "message": "پرینتری انتخاب نشده است."}
        font = data.get("font_px") or printing.resolve_font_px(
            self.main._fonts()[kind], self.main._default_font_px())
        offset_x, offset_y = data["offset"]
        try:
            rmode = data.get("render_mode") or "text"
            extra_kw = {"render_mode": rmode} if rmode != "text" else {}
            els = elements if elements is not None else (data.get("elements") or [])
            if els:
                _st, _ctx = self.main._sample_context(kind)
                import label_elements as _le
                extra_kw["elements"] = _le.apply_label_style(els, data.get("style"))
                extra_kw["context"] = _ctx
            printing.print_copies(self.printer_module, count if count is not None else self.main.history.get_kv(f"{kind}_copies", "1"),
                printer, self._sample_text(kind, template), box=(kind == "pass"),
                offset_x_mm=offset_x, offset_y_mm=offset_y, font_height_px=font,
                shift_mm=printing.print_shift(self.main.history.get_kv),
                style=data.get("style"),
                job_name=f"ICT Printer {kind.upper()} PREVIEW",
                **extra_kw,
                **self.main._paper_kwargs(printer))
        except Exception as exc:
            return {"ok": False, "kind": kind, "message": f"چاپ با خطا مواجه شد: {exc}"}
        self._repeat = None
        return {
            "ok": True, "kind": kind, "offset": list(data["offset"]),
            "message": (f"چاپ {kind.upper()} با جایگاه فعلی ارسال شد: "
                        f"X={offset_x:g}mm Y={offset_y:g}mm — چیزی ذخیره نشد."),
        }

    # ------------------------------------------------------------ صفحه‌کلید
    def _nudge_base(self, kind, direction, x, y, sample_id=None, code="", font_px=None):
        """مبنای گام: جایگاه فعلیِ ارسالی ← تکرار همان جهت ← جایگاه ذخیره‌شده."""
        explicit = _pair(x, y)
        if explicit is not None:
            return explicit
        last = self._repeat
        if last and last[0] == kind and last[1] == direction:
            return (last[2], last[3])
        sheet = self._sheet(kind, None, sample_id, code)
        if sheet is None:
            return (0.0, 0.0)
        saved = sheet["saved"]
        return (float(saved[0]), float(saved[1]))

    def nudge(self, kind, direction, fine=False, x=None, y=None, sample_id=None, code="",
              font_px=None, style=None):
        """یک گام جابه‌جایی (۰٫۵ میلی‌متر؛ با Ctrl نصف) بدون ذخیره در دیتابیس.

        رابط کاربری جایگاه فعلی را در `x`/`y` می‌فرستد. اگر فرستاده نشود، فشردن
        پیاپی یک جهت روی هم انباشته می‌شود و تغییر جهت از جایگاه ذخیره‌شده شروع می‌شود.
        """
        kind = _kind(kind)
        base = self._nudge_base(kind, direction, x, y, sample_id, code)
        try:
            next_x, next_y = printing.nudge_offset(base, direction,
                                                   NUDGE_FINE_MM if fine else NUDGE_MM)
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "kind": kind}
        try:
            data = self._build(kind, next_x, next_y, None, sample_id, code, font_px, style)
        except (ValueError, TypeError) as exc:
            return {"ok": False, "kind": kind, "message": f"فونت: {exc}"}
        if not data.get("ok"):
            return data
        self._repeat = (kind, direction, data["offset"][0], data["offset"][1])
        return data

    # ------------------------------------------------------------ طراح چندالمانی (۱.۶۰.۰)
    def preview_elements(self, kind, elements=None, sample_id=None, code=""):
        """پیش‌نمایش زندهٔ المان‌های مستقل بدون ذخیره در دیتابیس."""
        kind = _kind(kind)
        if kind == WITNESS_KIND:
            sample = self.witness.find_sample(sample_id, code) if self.witness else None
            if not sample:
                return {"ok": False, "kind": kind, "message": "کد شاهد پیدا نشد."}
            import witness_bridge as _wb
            # Preserve edited raw text while resolving witness-only variables.
            import label_elements as _le
            source = _le.parse_elements(elements or [])
            ctx = self.witness._context(sample)
            resolved = [dict(e, text=templates_text.render_template(e["text"], ctx, variables=_wb.SHEET_KEYS)) for e in source]
            items = _le.preview_elements(resolved)
            for item, original in zip(items, source):
                item["text"] = original["text"]
            return {"ok": True, "kind": kind, "elements": items}
        if kind not in ("pass", "fail"):
            return {"ok": False, "kind": kind, "message": "نوع برگه نامعتبر است."}
        import label_elements as _le
        _st, ctx = self.main._sample_context(kind)
        return {
            "ok": True,
            "kind": kind,
            "elements": _le.preview_elements(elements or [], ctx),
        }

    def save_elements(self, kind, elements=None, reference_id=None, sample_id=None, code=""):
        """ذخیرهٔ المان‌های مستقل در kv (لیست خالی = بازگشت به حالت ساده)."""
        kind = _kind(kind)
        if kind == WITNESS_KIND:
            if not self.witness or not self.witness.enabled:
                return {"ok": False, "kind": kind, "message": "نمونه‌های شاهد غیرفعال است."}
            result = self.witness.store.update_elements(sample_id, code, elements)
            result["kind"] = kind
            return result
        if kind not in ("pass", "fail"):
            return {"ok": False, "kind": kind, "message": "نوع برگه نامعتبر است."}
        import label_elements as _le
        serialized = _le.serialize_elements(elements or [])
        self.main.history.set_kv(f"{kind}_elements", serialized)
        if reference_id is not None:
            self.main.history.set_kv(f"{kind}_position_reference", str(reference_id or ""))
        _st, ctx = self.main._sample_context(kind)
        items = _le.preview_elements(serialized, ctx) if serialized else []
        msg = (f"{len(items)} المان برای {kind.upper()} ذخیره شد."
               if items else f"حالت چندالمانی {kind.upper()} پاک شد (بازگشت به حالت ساده).")
        return {"ok": True, "kind": kind, "elements": items, "message": msg}

