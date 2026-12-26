# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل پنجرهٔ اصلی (چاپ) برای رابط تازه — بدون tkinter، بدون سرور
# Version: 1.48.0
# -------------------------------------------------------------------
"""کارهایی که پنجرهٔ اصلی Tk انجام می‌داد، حالا از طریق یک پل به رابط HTML.

عمداً هیچ منطق چاپی این‌جا بازنویسی نشده است: `printing.list_windows_printers`،
`printing.print_label`، `printing.resolve_font_px`، `printing.detect_paper_mm` و
`templates_text.render_template` همان‌هایی هستند که پنجرهٔ Tk صدا می‌زند. تفاوت
فقط در «چه‌کسی دکمه را می‌زند» است، نه در «چه اتفاقی می‌افتد».

هم‌چنین `printer_app.py` دست‌نخورده است؛ این پل مسیر موازی و آزمایشی است.
"""
import time
from datetime import datetime

import permissions as perms
import printing
import templates_text
import text_style
import datetime_text

PASS_TEMPLATE_KEY = "pass_template"
FAIL_TEMPLATE_KEY = "fail_template"

# ۱.۶۶.۱۴۰: شمارش پرینترهای ویندوز گران است (روی سیستم ضعیف تا چند ثانیه).
# نتیجه چند ثانیه کش می‌شود تا هر بار باز شدن صفحهٔ چاپ باعث «هنگ» نشود.
PRINTER_CACHE_SECONDS = 10.0


class MainBridge:
    """API پنجرهٔ اصلی (چاپ) برای رابط تازه."""

    def __init__(self, history, username="", role="", code="", permissions=None,
                 window=None, folder_picker=None, printer_module=None):
        self.history = history
        # لایهٔ چاپ از بیرون تزریق می‌شود (۱.۴۲.۱) تا مثل بقیهٔ پل‌ها قابل تست باشد و
        # همهٔ چاپ‌ها از یک درگاه بروند؛ پیش‌فرض همان ماژول واقعی `printing` است.
        self.printer_module = printer_module or printing
        self.username = username or ""
        self.role = role or ""
        self.code = code or ""
        self.permissions = list(permissions or [])
        self.window = window          # پنجرهٔ webview (برای دیالوگ‌های بومی)
        # انتخاب پوشه از بیرون تزریق می‌شود تا این پل هیچ وابستگی‌ای به webview نداشته باشد
        self.folder_picker = folder_picker
        self.printer = self.history.get_kv("printer", "") or printing.get_default_printer() or ""
        self.folder = self.history.get_kv("folder", "") or ""
        # کشِ فهرست پرینترها (۱.۶۶.۱۴۰) — با `invalidate_printers()` باطل می‌شود
        self.printer_cache_seconds = PRINTER_CACHE_SECONDS
        self._printer_cache = None
        self._printer_cache_at = 0.0

    # ------------------------------------------------------------ کمکی
    def can(self, permission):
        return permission in self.permissions

    def set_user(self, username="", role="", code="", permissions=None):
        """به‌روزرسانی کاربرِ نشست (وقتی خودش را در بخش «کاربران» ویرایش می‌کند)."""
        self.username = username or ""
        self.role = role or ""
        self.code = code or ""
        self.permissions = list(permissions or [])

    def _templates(self):
        # ۱.۵۰.۳: کادر خالی ("" ذخیره‌شده) باید خالی بماند تا در چاپ خودکار هیچی
        # پرینت نشود؛ فقط وقتی کلید اصلاً در دیتابیس نباشد (None) پیش‌فرض برمی‌گردد.
        pass_val = self.history.get_kv(PASS_TEMPLATE_KEY, None)
        fail_val = self.history.get_kv(FAIL_TEMPLATE_KEY, None)
        return {
            "pass": self._default_pass() if pass_val is None else pass_val,
            "fail": self._default_fail() if fail_val is None else fail_val,
        }

    @staticmethod
    def _default_pass():
        import config
        return config.DEFAULT_PASS_TEMPLATE

    @staticmethod
    def _default_fail():
        import config
        return config.DEFAULT_FAIL_TEMPLATE

    def _fonts(self):
        return {"pass": self.history.get_kv("pass_font_px", "") or "",
                "fail": self.history.get_kv("fail_font_px", "") or ""}

    def _styles(self):
        """۱.۴۵.۰: سبک متن هر کادر (ضخیم/مورب/زیرخط/خط‌خورده) — ``"bold,italic"``."""
        return {"pass": text_style.to_string(self.history.get_kv("pass_style", "")),
                "fail": text_style.to_string(self.history.get_kv("fail_style", ""))}

    def datetime_mode(self):
        """۱.۴۸.۰: حالت تاریخ/ساعت لیبل — «مثل حالا» یا «شمسی و فارسی»."""
        return datetime_text.normalize(self.history.get_kv("datetime_mode", ""))

    def set_datetime_mode(self, mode):
        """ثبت حالت تاریخ/ساعت (از دکمه‌های صفحهٔ چاپ)."""
        if not self.can("templates"):
            return dict(self.state(), ok=False,
                        message="تغییر حالت تاریخ و ساعت مجوز «قالب‌ها» می‌خواهد.")
        chosen = datetime_text.normalize(mode)
        self.history.set_kv("datetime_mode", chosen)
        return dict(self.state(), ok=True,
                    message=f"تاریخ و ساعت: {datetime_text.label(chosen)}")

    def _default_font_px(self):
        try:
            return printing.parse_font_px(self.history.get_kv("print_font_px", "34"))
        except Exception:
            return 34

    def _offsets(self):
        """آفست هر کادر از تنظیمات (با پشتیبانی از کلید قدیمی مشترک)."""
        legacy_x = self.history.get_kv("offset_x_mm", "0")
        legacy_y = self.history.get_kv("offset_y_mm", "0")
        out = {}
        for kind in ("pass", "fail"):
            try:
                x = printing.parse_offset(self.history.get_kv(f"offset_{kind}_x_mm", legacy_x))
                y = printing.parse_offset(self.history.get_kv(f"offset_{kind}_y_mm", legacy_y))
            except Exception:
                x = y = 0.0
            out[kind] = [x, y]
        return out

    def _position_references(self, templates):
        """مختصات مرکز آخرین المان انتخاب‌شده، بدون تغییر هندسهٔ چاپ."""
        import label_elements
        result = {}
        for kind in ("pass", "fail"):
            items = label_elements.link_template_elements(
                self.history.get_kv(f"{kind}_elements", ""), templates[kind])
            selected = self.history.get_kv(f"{kind}_position_reference", "")
            item = next((e for e in items if e["id"] == selected), items[0] if items else None)
            result[kind] = ({"id": item["id"],
                             "x": item["x_mm"],
                             "y": item["y_mm"]}
                            if item else None)
        return result

    def _paper_kwargs(self, printer):
        """همان قاعدهٔ printer_app._paper_kwargs: اول تنظیم ذخیره‌شده، بعد خودِ درایور."""
        try:
            w = float(str(self.history.get_kv("paper_w_mm", "")).replace("٫", ".").replace(",", "."))
            h = float(str(self.history.get_kv("paper_h_mm", "")).replace("٫", ".").replace(",", "."))
            if 5 <= w <= 300 and 5 <= h <= 300:
                return {"paper_width_mm": w, "paper_height_mm": h}
        except (ValueError, TypeError):
            pass
        try:
            detected = printing.detect_paper_mm(printer)
        except Exception:
            detected = None
        if detected:
            try:
                return {"paper_width_mm": detected[0], "paper_height_mm": detected[1]}
            except (ValueError, TypeError, IndexError):
                pass
        return {}

    # ------------------------------------------------------------ خواندن
    def invalidate_printers(self):
        """کشِ فهرست پرینترها را دور می‌ریزد (بعد از «تازه‌سازی» یا انتخاب پرینتر)."""
        self._printer_cache = None
        self._printer_cache_at = 0.0

    def printer_names(self, force=False):
        """فهرست پرینترهای ویندوز — با کشِ کوتاه تا هر بار صفحهٔ چاپ سیستم را قفل نکند."""
        now = time.monotonic()
        cached = self._printer_cache
        if (not force and cached is not None
                and (now - self._printer_cache_at) < self.printer_cache_seconds):
            return list(cached)
        names = list(printing.list_windows_printers() or [])
        self._printer_cache = names
        self._printer_cache_at = now
        return list(names)

    def state(self):
        names = self.printer_names()
        default = printing.get_default_printer() or ""
        if default and default not in names:
            names.append(default)
        if self.printer and self.printer not in names:
            names.append(self.printer)
        if not self.printer and names:
            self.printer = default or names[0]
        return {
            "ok": True,
            "message": "",
            "printers": names,
            "printer": self.printer,
            "folder": self.folder,
            "templates": self._templates(),
            "fonts": self._fonts(),
            "styles": self._styles(),
            "copies": {kind: self.history.get_kv(f"{kind}_copies", "1") for kind in ("pass", "fail")},
            "render_modes": {
                "pass": self.history.get_kv("pass_render_mode", "text") or "text",
                "fail": self.history.get_kv("fail_render_mode", "text") or "text",
            },
            "style_labels": {kind: text_style.label(style)
                             for kind, style in self._styles().items()},
            "default_font_px": self._default_font_px(),
            # ۱.۴۸.۰: حالت تاریخ و ساعت روی لیبل + برچسب/توضیح فارسی‌اش
            "datetime_mode": self.datetime_mode(),
            "datetime_modes": list(datetime_text.MODES),
            "datetime_labels": dict(datetime_text.LABELS),
            "datetime_hints": dict(datetime_text.HINTS),
            "offsets": self._offsets(),
            "position_references": self._position_references(self._templates()),
            # همان شکلِ {serial} + دستورات QR/بارکد/چرخش/برش (۱.۶۳.۰)
            "variables": ["{%s}" % name for name in templates_text.ALLOWED_VARIABLES
                          if name not in ("username", "user_code")] + [
                "QR{{serial}}", "BARCODE{{serial}}", "R{90}", "{serial,1,5}",
                "{date,short}", "{date,compact}", "{time,short}",
            ],
            "user": {"username": self.username, "role": self.role, "code": self.code},
            "can": {key: self.can(key) for key in perms.KEYS},
        }

    # ------------------------------------------------------------ تنظیمات
    def choose_printer(self, name):
        name = (name or "").strip()
        data = self.state()
        if name and name not in data["printers"]:
            return dict(data, ok=False, message="این پرینتر در فهرست ویندوز نیست.")
        self.printer = name
        self.history.set_kv("printer", name)
        return dict(self.state(), message=f"پرینتر انتخاب شد: {name}" if name else "پرینتر برداشته شد.")

    def set_folder(self, path):
        path = (path or "").strip()
        if not path:
            return dict(self.state(), ok=False, message="مسیری انتخاب نشد.")
        import os
        if not os.path.isdir(path):
            return dict(self.state(), ok=False, message="این پوشه وجود ندارد.")
        self.folder = path
        self.history.set_kv("folder", path)
        return dict(self.state(), message="پوشهٔ گزارش‌ها ثبت شد.")

    def pick_folder(self):
        """دیالوگ بومی انتخاب پوشه؛ تابعِ انتخاب از راه‌انداز تزریق می‌شود (بدون مرورگر)."""
        if self.folder_picker is None:
            return dict(self.state(), ok=False, message="انتخاب پوشه در دسترس نیست.")
        try:
            path = self.folder_picker()
        except Exception as exc:
            return dict(self.state(), ok=False, message=f"انتخاب پوشه ممکن نشد: {exc}")
        if not path:
            return dict(self.state(), ok=False, message="انتخابی انجام نشد.")
        path = path[0] if isinstance(path, (list, tuple)) else path
        return self.set_folder(path)

    def save_templates(self, data=None):
        """متن و فونت هر کادر را ذخیره می‌کند (۱.۴۲.۱: ارقام فارسی و اعتبارسنجی فونت).

        فونت با `printing.parse_font_px` نرمال می‌شود تا «۴۸» فارسی هم ذخیره شود و
        مقدار نامعتبر **بی‌صدا** به پیش‌فرض برنگردد (شکایت «فونت ذخیره نمی‌شود و چاپ نمی‌شود»).
        """
        if not self.can("templates"):
            return dict(self.state(), ok=False,
                        message="ذخیرهٔ قالب‌ها مجوز «قالب‌ها» می‌خواهد.")
        data = data if isinstance(data, dict) else {}
        text_keys = {"pass_template": PASS_TEMPLATE_KEY, "fail_template": FAIL_TEMPLATE_KEY}
        font_keys = {"pass_font_px": "pass_font_px", "fail_font_px": "fail_font_px"}
        saved = 0
        for key, kv_key in text_keys.items():
            if key in data:
                self.history.set_kv(kv_key, str(data.get(key) or ""))
                saved += 1
        # ۱.۴۵.۰: سبک متنِ هر کادر — «bold,italic» یا دیکشنری بولی
        for kind in ("pass", "fail"):
            for candidate in (f"{kind}_style", f"{kind}_style_flags"):
                if candidate in data:
                    self.history.set_kv(f"{kind}_style",
                                        text_style.to_string(data.get(candidate)))
                    saved += 1
                    break
        for key, kv_key in font_keys.items():
            if key not in data:
                continue
            raw = str(data.get(key) or "").strip()
            if raw:
                kind = "PASS" if "pass" in key else "FAIL"
                try:
                    raw = str(printing.parse_font_px(raw))
                except (ValueError, TypeError) as exc:
                    return dict(self.state(), ok=False,
                                message=f"فونت کادر {kind}: {exc}")
            self.history.set_kv(kv_key, raw)
            saved += 1
        for mode_key in ("pass_render_mode", "fail_render_mode"):
            if mode_key in data:
                import codes as _codes
                self.history.set_kv(mode_key, _codes.normalize_mode(data.get(mode_key)))
                saved += 1
        if not saved:
            return dict(self.state(), ok=False, message="چیزی برای ذخیره نبود.")
        return dict(self.state(), message="متن و فونت کادرها ذخیره شد.")

    # ------------------------------------------------------------ چاپ
    def _sample_context(self, kind):
        now = datetime.now()
        status = "PASS" if kind == "pass" else "FAIL"
        shown = datetime_text.convert(
            {"date": now.strftime("%m/%d/%y"), "time": now.strftime("%H:%M:%S")},
            self.datetime_mode())
        return status, {
            "serial": "123456", "barcode": "123456",
            "date": shown["date"], "time": shown["time"], "status": status,
            "filename": "sample_report.txt", "id": "123456",
            "user": self.username or self.code, "user-code": self.code,
            "username": self.username, "user_code": self.code,
        }

    def print_test(self, kind, template=None, font=None, style=None):
        """چاپ آزمایشی کادر PASS/FAIL — دقیقاً مثل `printer_app.test_template_print`.

        ``template``/``font``: ۱.۴۲.۱ — رابط، **همان چیزی که روی صفحه می‌بیند** می‌فرستد
        (قانون «چاپ = آنچه می‌بینی»)، پس حتی بدون ذخیره هم متن و فونت تازه چاپ می‌شود.
        """
        kind = "fail" if str(kind).lower() == "fail" else "pass"
        if not self.can("print"):
            return dict(self.state(), ok=False, message="این کاربر مجوز چاپ ندارد.")
        if not self.printer:
            return dict(self.state(), ok=False, message="پرینتری انتخاب نشده است.")
        if template is None:
            saved_template = self._templates()[kind]
        else:
            saved_template = str(template)
        template = saved_template
        if not template.strip():
            return dict(self.state(), ok=False, message="متن کادر خالی است.")
        status, ctx = self._sample_context(kind)
        text = templates_text.render_template(template, ctx)
        panel_font = self._fonts()[kind] if font is None else font
        font = printing.resolve_font_px(panel_font, self._default_font_px())
        off_x, off_y = self._offsets()[kind]
        if style is None:
            style = self._styles()[kind]
        try:
            rmode = self.history.get_kv(f"{kind}_render_mode", "text") or "text"
            extra_kw = {"render_mode": rmode} if rmode != "text" else {}
            raw_els = self.history.get_kv(f"{kind}_elements", "") or ""
            if raw_els.strip():
                import label_elements
                extra_kw["elements"] = label_elements.apply_label_style(
                    label_elements.link_template_elements(raw_els, template), style)
                extra_kw["context"] = ctx
            printing.print_copies(self.printer_module, self.history.get_kv(f"{kind}_copies", "1"), self.printer, text, box=(kind == "pass"),
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=font, style=style,
                                 shift_mm=printing.print_shift(self.history.get_kv),
                                 job_name=f"ICT Printer {status} TEST",
                                 **self._paper_kwargs(self.printer),
                                 **extra_kw)
        except Exception as exc:
            return dict(self.state(), ok=False,
                        message=f"چاپ با خطا مواجه شد: {exc}")
        return dict(self.state(), message=f"چاپ تست {status} ارسال شد — تعداد {self.history.get_kv(f'{kind}_copies', '1')} · فونت {font}px · "
                                          f"سبک {text_style.label(style)}")

    def print_test_text(self, text=None, font=None):
        """چاپ متن آزمایشی تنظیمات — دقیقاً مثل `printer_app.test_print`.

        ۱.۴۲.۱: ``text``/``font`` از روی صفحه می‌آیند (بدون نیاز به ذخیرهٔ قبلی).
        """
        if not self.can("print"):
            return dict(self.state(), ok=False, message="این کاربر مجوز چاپ ندارد.")
        if not self.printer:
            return dict(self.state(), ok=False, message="پرینتری انتخاب نشده است.")
        import config
        if text is None:
            text = self.history.get_kv("test_print_text", "") or config.DEFAULT_TEST_TEXT
        text = str(text)
        if not text.strip():
            return dict(self.state(), ok=False, message="متن چاپ آزمایشی خالی است.")
        off_x, off_y = self._offsets()["pass"]
        font = printing.resolve_font_px(font, self._default_font_px())
        try:
            self.printer_module.print_label(self.printer, text, box=True,
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=font, style=self._styles()["pass"],
                                 shift_mm=printing.print_shift(self.history.get_kv),
                                 **self._paper_kwargs(self.printer))
        except Exception as exc:
            return dict(self.state(), ok=False,
                        message=f"چاپ با خطا مواجه شد: {exc}")
        return dict(self.state(), message=f"چاپ آزمایشی ارسال شد — جایگاه X={off_x}mm "
                                          f"Y={off_y}mm — فونت {font}px")

    def open_folder(self):
        """باز کردن پوشهٔ گزارش‌ها در ویندوز (بدون مرورگر)."""
        import os
        if not self.folder or not os.path.isdir(self.folder):
            return dict(self.state(), ok=False, message="پوشهٔ گزارش‌ها تنظیم نشده است.")
        try:
            os.startfile(self.folder)      # ویندوز
        except AttributeError:
            return dict(self.state(), ok=False, message="باز کردن پوشه فقط در ویندوز کار می‌کند.")
        except Exception as exc:
            return dict(self.state(), ok=False, message=f"باز شدن پوشه ممکن نشد: {exc}")
        return dict(self.state(), message="پوشه باز شد.")
