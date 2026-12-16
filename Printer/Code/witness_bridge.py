# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل «نمونه‌های شاهد» — فهرست/ثبت/چاپ برگهٔ مخصوص هر کد، بدون tkinter و webview
# Version: 1.48.0
# -------------------------------------------------------------------
"""برگهٔ چاپ هر کد شاهد **یونیک** است و با PASS/FAIL فرق دارد (درخواست صاحب پروژه).

قراردادها:
- متن برگه از `templates_text.render_template` می‌آید (بدون eval) و متغیرهای مخصوص
  برگه `{code}` و `{title}` هم پذیرفته می‌شوند؛ بقیهٔ متغیرها همان‌های برنامه‌اند.
- فونت و جایگاه X/Y هر کد از خود همان ردیف می‌آید؛ خالی‌بودن فونت = فونت عمومی برنامه.
- چاپ از همان `printing.print_label` استفاده می‌کند (بدون کادر، مثل FAIL) تا مسیر چاپ
  یکی باشد؛ ماژول چاپ تزریقی است تا بدون پرینتر واقعی تست شود.
- هر چاپ موفق یک رویداد `result="witness"` («چاپ شاهد») در تاریخچهٔ محلی می‌گذارد؛
  ضدتکرار روی برگهٔ شاهد اعمال نمی‌شود (یک کد هر چند بار لازم شد چاپ می‌شود).
- کلید کلی `witness_enabled` در «تنظیمات» همهٔ متدها را می‌بندد (دسترسی قابل تنظیم).
"""
from datetime import datetime

import datetime_text
import default_templates
import jalali
import printing
import templates_text
import text_style
import witness_match

ENABLED_KEY = "witness_enabled"
RESULT = "witness"          # نتیجهٔ رویداد در تاریخچه («چاپ شاهد»)
STATUS = "WITNESS"

# متغیرهایی که فقط در برگهٔ شاهد معنا دارند (به ALLOWED_VARIABLES دست نمی‌زنیم)
SHEET_KEYS = ("code", "title", "barcode", "serial")
SHEET_VARIABLES = ("{code}", "{title}", "{serial}", "{barcode}", "{date}", "{time}", "{USER}", "{USER-CODE}")

# هر نمونه کاربرد واقعی در متن شاهد دارد؛ نام‌های هم‌معنی دوباره نمایش داده نمی‌شوند.
SHEET_COMMANDS = (
    ("{code}", "کد همین نمونهٔ شاهد"),
    ("{title}", "عنوان همین نمونهٔ شاهد"),
    ("{barcode}", "بارکد قطعهٔ ثبت‌شده برای همین شاهد"),
    ("{date}", "تاریخ چاپ"),
    ("{time}", "ساعت چاپ"),
    ("{USER}", "نام کاربری اپراتور"),
    ("{USER-CODE}", "کد کاربر اپراتور"),
    ("{barcode,2,10}", "برش بارکد از نویسهٔ دوم تا دهم، شامل هر دو"),
    ("{date,short}", "تاریخ کوتاه"),
    ("{date,compact}", "تاریخ بدون جداکننده"),
    ("{time,short}", "ساعت و دقیقه بدون ثانیه"),
    ("QR{{barcode}}", "تولید QR از بارکد قطعه"),
    ("BARCODE{{barcode}}", "بارکد خطی Code 128؛ فقط نویسه‌های ASCII"),
    ("R{90}", "چرخش متن یا کد همان خط به اندازهٔ ۹۰ درجه"),
)

OFF_MESSAGE = ("«نمونه‌های شاهد» در «تنظیمات ← چاپ و ابعاد» خاموش شده است؛ "
               "برای استفاده دوباره روشنش کنید.")
DISABLED_VALUES = ("0", "off", "false", "no", "خاموش")


# ---------------------------------------------------------------- کلید کلی
import logging

logger = logging.getLogger(__name__)

def is_enabled(history):
    """آیا صفحهٔ نمونه‌های شاهد روشن است؟ (پیش‌فرض: روشن)"""
    raw = str(history.get_kv(ENABLED_KEY, "1") or "").strip().lower()
    return raw not in DISABLED_VALUES


def set_enabled(history, value):
    """روشن/خاموش‌کردن کلی صفحه (ادمین، از «تنظیمات»)."""
    text = value if isinstance(value, bool) else str(value or "").strip().lower()
    on = True if text is True else (False if text is False else text not in DISABLED_VALUES)
    history.set_kv(ENABLED_KEY, "1" if on else "0")
    return on


# ---------------------------------------------------------------- متن برگه
def sheet_context(code, title="", user_code="", username="", now=None, barcode="",
                  datetime_mode=None):
    """متغیرهای برگهٔ شاهد — همان شکل و همان نام‌های قالب‌های PASS/FAIL.

    ۱.۵۲.۰:
      - `{serial}` و `{barcode}` هر دو به بارکد قطعه اشاره می‌کنند و قابلیت برش
        (`{serial,2,10}` و `{barcode,2,10}`) دارند.
      - تاریخ و ساعت از `datetime_text.convert` عبور می‌کنند تا در حالت شمسی
        با ارقام و تاریخ فارسی چاپ شوند.
    """
    now = now or datetime.now()
    raw_dt = {"date": now.strftime("%m/%d/%y"), "time": now.strftime("%H:%M:%S")}
    if datetime_text.uses_jalali(datetime_mode):
        shown = datetime_text.convert(raw_dt, datetime_mode)
    else:
        shown = {"date": now.strftime("%Y/%m/%d"), "time": now.strftime("%H:%M:%S")}
    bc = str(barcode or "")
    return {
        "code": str(code or ""), "title": str(title or ""),
        "barcode": bc, "serial": bc,
        "date": shown["date"], "time": shown["time"],
        "user": str(username or user_code or ""),
        "user-code": str(user_code or ""),
        "username": str(username or ""),
        "user_code": str(user_code or ""),
    }


def render_sheet(sample, context):
    """متن نهایی برگهٔ همان کد (متغیر ناشناخته دست‌نخورده می‌ماند)."""
    template = str((sample or {}).get("template") or "")
    return templates_text.render_template(template, context, variables=SHEET_KEYS)


def layout_elements(sample, context, template=None, elements=None, style=None):
    """Resolve linked witness elements without altering their persisted templates."""
    import label_elements
    source = sample.get("template", "") if template is None else template
    raw = sample.get("elements", "") if elements is None else elements
    linked = label_elements.link_template_elements(raw, source)
    linked = label_elements.apply_label_style(linked, style)
    result = []
    for item in linked:
        item = dict(item)
        item["text"] = templates_text.render_template(item["text"], context, variables=SHEET_KEYS)
        result.append(item)
    return result


def preview_layout(sample, context, template=None, elements=None, style=None):
    import label_elements
    source = sample.get("template", "") if template is None else template
    raw = sample.get("elements", "") if elements is None else elements
    linked = label_elements.apply_label_style(label_elements.link_template_elements(raw, source), style)
    resolved = layout_elements(sample, context, template, elements, style)
    rendered = label_elements.preview_elements(resolved)
    for item, original in zip(rendered, linked):
        item["text"] = original["text"]
    return rendered


def print_sheet(printer_name, sample, context, paper=None, default_font_px=None,
                printer_module=None, shift_mm=None):
    """ارسال برگهٔ همین کد به پرینتر؛ خروجی: متن و فونتِ استفاده‌شده.

    خطاها استثنا می‌شوند تا لایهٔ بالاتر پیام فارسی بسازد (همان قاعدهٔ `printing`).
    """
    printer_name = str(printer_name or "").strip()
    if not printer_name:
        raise RuntimeError("پرینتری انتخاب نشده است.")
    text = render_sheet(sample, context)
    if not text.strip():
        raise RuntimeError("متن برگهٔ شاهد خالی است.")
    font = printing.resolve_font_px((sample or {}).get("font_px"), default_font_px)
    offset_x = printing.parse_offset((sample or {}).get("offset_x_mm"))
    offset_y = printing.parse_offset((sample or {}).get("offset_y_mm"))
    module = printer_module or printing
    # ۱.۴۵.۰: سبک متن همان برگه (ضخیم/مورب/زیرخط/خط‌خورده) — خالی = ساده
    style = text_style.to_string((sample or {}).get("style"))
    mode = str((sample or {}).get("render_mode") or "text")
    elements = layout_elements(sample, context, style=style)
    extra = {}
    if elements:
        extra["elements"] = elements
    if mode != "text":
        extra["render_mode"] = mode
    printing.print_copies(module, (sample or {}).get("copies", 1), printer_name, text, box=False,
                       offset_x_mm=offset_x, offset_y_mm=offset_y,
                       font_height_px=font, style=style, shift_mm=shift_mm,
                       job_name=f"ICT Printer {STATUS} {(sample or {}).get('code', '')}",
                       **extra, **(paper or {}))
    return {"text": text, "font_px": font, "offset": (offset_x, offset_y), "style": style,
            "copies": printing.parse_copies((sample or {}).get("copies", 1))}


class WitnessBridge:
    """API صفحهٔ «نمونه‌های شاهد» برای رابط تازه (و پنجرهٔ Tk از همان‌ها استفاده می‌کند)."""

    def __init__(self, store, main_bridge, printer_module=None):
        self.store = store
        self.main = main_bridge
        self.printer_module = printer_module or printing

    # ------------------------------------------------------------ کمکی
    @property
    def enabled(self):
        return is_enabled(self.main.history)

    def _off(self):
        return {"ok": False, "disabled": True, "enabled": False, "message": OFF_MESSAGE,
                "rows": [], "count": 0, "total": 0, "query": ""}

    def _off_or_none(self):
        return self._off() if not self.enabled else None

    @staticmethod
    def _decorate(row):
        item = dict(row)
        # ۱.۴۲.۵: شناسه همیشه عددی و در دسترس رابط است (حتی اگر دیتابیس قدیمی بوده)
        if item.get("id") is not None:
            try:
                item["id"] = int(item["id"])
            except (TypeError, ValueError):
                item["id"] = None
        item["updated_text"] = jalali.format_datetime(row.get("updated_at"))
        item["offset_text"] = f"X={row.get('offset_x_mm') or 0} · Y={row.get('offset_y_mm') or 0}"
        item["font_text"] = f"{row['font_px']}px" if str(row.get("font_px") or "").strip() \
            else "خودکار"
        item["barcode"] = str(row.get("part_barcode") or "").strip()
        item["barcode_text"] = item["barcode"] or "—"
        # ۱.۴۵.۰: سبک متن — هم رشتهٔ ذخیره‌شده و هم بولین‌های آمادهٔ رابط
        item["style"] = text_style.to_string(row.get("style"))
        item["style_flags"] = text_style.normalize(item["style"])
        item["style_text"] = text_style.label(item["style"])
        return item

    def _context(self, sample):
        return sheet_context(sample.get("code", ""), sample.get("title", ""),
                             user_code=getattr(self.main, "code", ""),
                             username=getattr(self.main, "username", ""),
                             barcode=sample.get("part_barcode", ""),
                             datetime_mode=self.main.datetime_mode() if hasattr(self.main, "datetime_mode") else None)

    # ------------------------------------------------------------ خواندن
    def list(self, search=""):
        off = self._off_or_none()
        if off is not None:
            return off
        query = str(search or "").strip()
        rows = [self._decorate(row) for row in self.store.list(query)]
        return {
            "ok": True, "message": "", "enabled": True,
            "printer": (self.main.printer or "").strip(),
            "rows": rows, "count": len(rows), "total": self.store.count(), "query": query,
            "variables": list(SHEET_VARIABLES),
            "commands": [{"token": token, "description": description} for token, description in SHEET_COMMANDS],
            "default_template": default_templates.read(self.main.history)["witness"],
            "font_px": self.main._default_font_px(),
        }

    def state(self, message=""):
        data = self.list("")
        data["message"] = message
        return data

    # ------------------------------------------------------------ نوشتن
    # ------------------------------------------------------------ جایگاه و کپی (۱.۴۳.۰)
    def find_sample(self, sample_id=None, code=""):
        """ردیف شاهد با شناسه یا کد (برای پیش‌نمایش/جایگاه همان کد)."""
        try:
            return self.store.find(sample_id, code)
        except Exception:
            return None

    def sheet_text(self, sample, template=None):
        """متن نهایی برگهٔ همان کد؛ اگر متنی از فرم آمده باشد، همان (چاپ = آنچه می‌بینی)."""
        source = dict(sample or {})
        if template is not None:
            source["template"] = template
        return render_sheet(source, self._context(source))

    def sheet_font(self, sample=None):
        """فونت مؤثر همان برگه (خالی = فونت عمومی برنامه)."""
        return printing.resolve_font_px((sample or {}).get("font_px"),
                                        self.main._default_font_px())

    def set_offsets(self, sample_id=None, code="", x=None, y=None):
        off = self._off_or_none()
        if off is not None:
            return off
        return self.store.update_offsets(sample_id, code, x, y)

    def set_font(self, sample_id=None, code="", font_px=None):
        """۱.۴۳.۱: فونتِ برگهٔ همان کد را از پنجرهٔ پیش‌نمایش ثبت می‌کند."""
        off = self._off_or_none()
        if off is not None:
            return off
        return self.store.update_font(sample_id, code, font_px)

    def set_style(self, sample_id=None, code="", style=None):
        """۱.۴۵.۰: ثبت سبک متنِ برگهٔ همین کد (ضخیم/مورب/زیرخط/خط‌خورده)."""
        off = self._off_or_none()
        if off is not None:
            return off
        result = self.store.update_style(sample_id, code, style)
        if not result.get("ok"):
            return {"ok": False, "message": result.get("message", "ثبت سبک انجام نشد."),
                    "sample": None}
        return {"ok": True, "message": result["message"],
                "sample": self._decorate(result["sample"])}

    def by_barcode(self, barcode):
        """۱.۴۴.۰: پیدا کردن نمونه از روی «بارکد قطعه» (خواندن با بارکدخوان)."""
        off = self._off_or_none()
        if off is not None:
            return off
        wanted = str(barcode or "").strip()
        if not wanted:
            return {"ok": False, "message": "بارکد خالی است — بارکد لیبل را بخوانید یا بچسبانید.",
                    "sample": None}
        sample = self.store.by_barcode(wanted)
        if sample is None:
            return {"ok": False, "sample": None,
                    "message": f"هیچ نمونهٔ شاهدی با بارکد «{wanted}» پیدا نشد."}
        row = self._decorate(sample)
        return {"ok": True, "sample": row, "how": witness_match.HOW_LABELS.get("serial", ""),
                "message": f"کد شاهد «{row['code']}» با بارکد «{row['barcode']}» پیدا شد."}

    def set_barcode(self, sample_id=None, code="", barcode=None):
        """۱.۴۴.۰: ثبت/پاک‌کردن فقط «بارکد قطعه» همان ردیف."""
        off = self._off_or_none()
        if off is not None:
            return off
        sample = self.store.find(sample_id, code)
        owner = None
        if sample is not None and str(barcode or "").strip():
            owner = self.store.barcode_owner(barcode, sample.get("id"))
        result = self.store.update_barcode(sample_id, code, barcode)
        if not result.get("ok"):
            return {"ok": False, "message": result.get("message", "ثبت بارکد انجام نشد."),
                    "sample": None}
        message = result["message"]
        if owner is not None:
            message += (f" توجه: بارکد «{owner.get('part_barcode')}» قبلاً برای کد "
                        f"«{owner.get('code')}» ثبت شده؛ چاپ خودکار همان کدِ قدیمی را انتخاب می‌کند.")
        return {"ok": True, "message": message, "sample": self._decorate(result["sample"]),
                "conflict": owner.get("code") if owner else ""}

    def copy(self, sample_id=None, code=""):
        """کپی یک کد شاهد با متن/فونت/جایگاه خودش؛ مبدأ دست نمی‌خورد."""
        off = self._off_or_none()
        if off is not None:
            return off
        result = self.store.copy(sample_id, code)
        if not result.get("ok"):
            return {"ok": False, "message": result.get("message", "کپی انجام نشد."),
                    "sample": None}
        return {"ok": True, "message": result["message"], "sample": result.get("sample")}

    def save(self, data=None):
        off = self._off_or_none()
        if off is not None:
            return off
        result = self.store.save(data)
        if not result.get("ok"):
            return {"ok": False, "message": result.get("message", "ذخیره انجام نشد.")}
        message = result["message"]
        sample = result.get("sample") or {}
        barcode = str(sample.get("part_barcode") or "").strip()
        if barcode:      # ۱.۴۴.۰: بارکد تکراری مجاز است، ولی باید دیده شود
            owner = self.store.barcode_owner(barcode, sample.get("id"))
            if owner is not None:
                message += (f" بارکد «{barcode}» برای کد «{owner.get('code')}» هم ثبت است؛ "
                            "چاپ خودکار کدِ قدیمی‌تر را انتخاب می‌کند.")
        return {"ok": True, "message": message, "sample": sample}

    def delete(self, sample_id=None, code=""):
        off = self._off_or_none()
        if off is not None:
            return off
        result = self.store.delete(sample_id, code)
        if not result.get("ok"):
            return {"ok": False, "message": result.get("message", "حذف انجام نشد.")}
        return {"ok": True, "message": result["message"]}

    # ------------------------------------------------------------ چاپ
    def print_sheet(self, sample_id=None, code="", template=None, offset=None, font_px=None,
                    style=None, elements=None, render_mode=None, copies=None):
        """چاپ برگهٔ همان کد.

        `template` / `offset` / `font_px` اختیاری‌اند و «چاپ همین» در پنجرهٔ پیش‌نمایش از
        آن‌ها استفاده می‌کند: دقیقاً همان چیزی که روی صفحه دیده می‌شود، بدون ذخیره.
        """
        off = self._off_or_none()
        if off is not None:
            return off
        sample = self.store.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد."}
        sheet = dict(sample)
        if copies is not None:
            try:
                sheet["copies"] = printing.parse_copies(copies)
            except ValueError as exc:
                return {"ok": False, "message": str(exc)}
        if template is not None:
            sheet["template"] = template
        if offset is not None:
            try:
                sheet["offset_x_mm"] = str(float(offset[0]))
                sheet["offset_y_mm"] = str(float(offset[1]))
            except (TypeError, ValueError, IndexError):
                pass
        if font_px is not None and str(font_px).strip():
            sheet["font_px"] = font_px
        if style is not None:            # ۱.۴۵.۰: سبکِ روی صفحه (بدون ذخیره)
            sheet["style"] = text_style.to_string(style)
        if elements is not None:
            import label_elements
            sheet["elements"] = label_elements.serialize_elements(elements)
        if render_mode is not None:
            if render_mode not in ("text", "qr", "barcode"):
                return {"ok": False, "message": "نوع چاپ نامعتبر است."}
            sheet["render_mode"] = render_mode
        printer = (self.main.printer or "").strip()
        try:
            data = print_sheet(printer, sheet, self._context(sheet),
                               paper=self.main._paper_kwargs(printer),
                               default_font_px=self.main._default_font_px(),
                               printer_module=self.printer_module,
                               shift_mm=printing.print_shift(self.main.history.get_kv))
        except Exception as exc:
            return {"ok": False, "message": f"چاپ برگهٔ شاهد با خطا مواجه شد: {exc}"}
        detail = f"برگهٔ شاهد «{sample['code']}»"
        if sample.get("title"):
            detail += f" — {sample['title']}"
        detail += f" · توسط {getattr(self.main, 'username', '') or '—'}"
        try:
            self.main.history.record_event(unique_id=sample["code"], filename="",
                                           status=STATUS, result=RESULT,
                                           printer=printer, detail=detail,
                                           user=getattr(self.main, "username", ""))
        except Exception:      # ثبت تاریخچه نباید چاپ موفق را «ناموفق» نشان دهد
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        return {"ok": True, "font_px": data["font_px"], "style": data.get("style", ""),
                "message": (f"برگهٔ شاهد «{sample['code']}» به پرینتر «{printer}» "
                            f"ارسال شد — تعداد {data['copies']} · فونت {data['font_px']}px · "
                            f"سبک {text_style.label(data.get('style'))}")}
