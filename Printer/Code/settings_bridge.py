# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل تنظیمات (ظاهر، چاپ و ابعاد، متن آزمایشی، پشتیبان) برای رابط HTML — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان چیزهایی که `printer_app.open_settings` ذخیره می‌کرد، با همان اعتبارسنجی‌ها.

کلیدهای دیتابیس و توابع عوض نشده‌اند: `print_font_px` · `test_print_text` ·
`paper_w_mm` · `paper_h_mm` · `preview_canvas_w_mm` · `preview_canvas_h_mm` ·
`theme.set_theme` · `printing.set_custom_paper_size` · `backup.create/inspect/restore`.

تنها چیز تازه «نگاشت تم به توکن‌های CSS» است: پالت `theme.THEMES` (که Tk استفاده
می‌کند) به متغیرهای CSS رابط تازه تبدیل می‌شود تا هر دو رابط یک تم داشته باشند.
توکن‌های تم پیش‌فرض (`analyzer`) عیناً همان مقادیر `ui/style.css` هستند؛ تست
`test_settings_bridge.py` این برابری را قفل می‌کند تا ظاهر پذیرفته‌شده عوض نشود.
"""
import os
import sqlite3

import backup
import config
import default_templates
import jalali
import printing
import storage
import theme
import token_bridge
import watch_bridge
import witness_bridge

DEFAULT_TEST_TEXT = config.DEFAULT_TEST_TEXT
DEFAULT_FONT_PX = 34

# توکن‌های «برگ» CSS (توکن‌های مشتق مثل --panel از روی این‌ها ساخته می‌شوند).
ANALYZER_CSS = {
    "--bg": "#0b1120",
    "--bg-deep": "#020617",
    "--surface": "#0f172a",
    "--panel-solid": "#1e293b",
    "--header": "#111827",
    "--surface-rgb": "15,23,42",
    "--panel-rgb": "30,41,59",
    "--bg-deep-rgb": "2,6,23",
    "--accent-rgb": "0,242,255",
    "--glow-rgb": "56,189,248",
    "--deep-rgb": "0,114,255",
    "--grad-rgb": "0,198,255",
    "--line": "rgba(255,255,255,.06)",
    "--line-strong": "rgba(255,255,255,.12)",
    "--primary": "#00f2ff",
    "--primary-soft": "#a5f3fc",
    "--primary-ink": "#04222a",
    "--deep": "#0072ff",
    "--grad-from": "#00c6ff",
    "--grad-to": "#0072ff",
    "--strip-end": "#7bfaff",
    "--success": "#00ff99",
    "--danger": "#ff0055",
    "--warning": "#ffcc00",
    "--text": "#f8fafc",
    "--muted": "#94a3b8",
    "--faint": "#64748b",
    "--field": "rgba(255,255,255,.05)",
    "--field-focus": "rgba(2,6,23,.6)",
}

_SWATCH_KEYS = ("BG", "CARD", "FIELD", "ACCENT", "ACCENT_DEEP", "ERROR")
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


# ---------------------------------------------------------------- توابع خالص
import logging

logger = logging.getLogger(__name__)

def _digits(text):
    """ارقام فارسی/عربی را به انگلیسی تبدیل می‌کند (ورودی کاربر ممکن است فارسی باشد)."""
    return str(text if text is not None else "").strip().translate(_DIGIT_MAP)


def _mm(text):
    """همان `_mm` پنجرهٔ تنظیمات Tk: عدد بین ۵ تا ۳۰۰ میلی‌متر، وگرنه ValueError."""
    raw = _digits(text).replace("٬", "").replace(",", ".")
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("ابعاد لیبل باید عدد باشند (مثلاً ۴۰ و ۳۰)")
    if not (5 <= value <= 300):
        raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
    return value


def _rgb_triplet(color):
    """«#0b1120» → «11,17,32» (برای rgba(var(--x),.5) در CSS)."""
    value = theme.normalize_hex(color).lstrip("#")
    return ",".join(str(int(value[i:i + 2], 16)) for i in (0, 2, 4))


def _css_from_palette(palette):
    """پالت Tk → همان توکن‌های CSS (کلیدها دقیقاً برابر ANALYZER_CSS)."""
    bg, surface, card = palette["BG"], palette["SURFACE"], palette["CARD"]
    accent, accent_deep = palette["ACCENT"], palette["ACCENT_DEEP"]
    bg_deep = theme.lerp_hex(bg, "#000000", 0.7)
    grad_from = theme.lerp_hex(accent_deep, accent, 0.18)
    return {
        "--bg": bg,
        "--bg-deep": bg_deep,
        "--surface": surface,
        "--panel-solid": card,
        "--header": theme.lerp_hex(surface, bg, 0.4),
        "--surface-rgb": _rgb_triplet(surface),
        "--panel-rgb": _rgb_triplet(card),
        "--bg-deep-rgb": _rgb_triplet(bg_deep),
        "--accent-rgb": _rgb_triplet(accent),
        "--glow-rgb": _rgb_triplet(accent),
        "--deep-rgb": _rgb_triplet(accent_deep),
        "--grad-rgb": _rgb_triplet(grad_from),
        "--line": ANALYZER_CSS["--line"],
        "--line-strong": ANALYZER_CSS["--line-strong"],
        "--primary": accent,
        "--primary-soft": palette["ACCENT_HOVER"],
        "--primary-ink": palette["ON_ACCENT"],
        "--deep": accent_deep,
        "--grad-from": grad_from,
        "--grad-to": accent_deep,
        "--strip-end": palette["ACCENT_HOVER"],
        "--success": palette["OK"],
        "--danger": palette["ERROR"],
        "--warning": palette["WARN"],
        "--text": palette["TEXT"],
        "--muted": palette["MUTED"],
        "--faint": theme.lerp_hex(palette["MUTED"], bg, 0.5),
        "--field": ANALYZER_CSS["--field"],
        "--field-focus": f"rgba({_rgb_triplet(bg_deep)},.6)",
    }


def theme_css(name):
    """توکن‌های CSS یک تم (تم پیش‌فرض = همان مقادیر `ui/style.css`)."""
    if name == theme.DEFAULT_THEME:
        return dict(ANALYZER_CSS)
    return _css_from_palette(theme.THEMES[name])


def theme_swatches(name):
    """شش رنگ نمونهٔ تم — همان ترتیبی که پنجرهٔ تنظیمات Tk نشان می‌داد."""
    palette = theme.THEMES[name]
    return [palette[key] for key in _SWATCH_KEYS]


def parse_display_zoom(value, minimum, maximum):
    raw = _digits(value).strip()
    if not raw.isascii() or not raw.isdigit() or not minimum <= int(raw) <= maximum:
        raise ValueError(f"مقدار زوم باید عدد صحیح بین {minimum} و {maximum} باشد")
    return int(raw)


# ۱.۶۶.۱۴۰: «حالت سبک» برای سیستم‌های ضعیف — auto یعنی خودش تصمیم بگیرد
LITE_MODES = ("auto", "on", "off")
LITE_LABELS = {"auto": "خودکار (تشخیص سیستم)", "on": "روشن — افکت‌ها کم", "off": "خاموش"}


def ui_lite(history):
    """حالت سبکِ رابط: auto / on / off (نامعتبر = auto؛ هیچ‌وقت خطا نمی‌دهد)."""
    value = str(history.get_kv("ui_lite", "auto") or "auto").strip().lower()
    return value if value in LITE_MODES else "auto"


def display_zoom(history, key, minimum, maximum):
    try:
        return parse_display_zoom(history.get_kv(key, "100"), minimum, maximum)
    except (ValueError, TypeError):
        return 100


def _shift_value(history, key):
    """مقدار جابه‌جایی کلی از kv — نامعتبر = صفر (نباید ذخیرهٔ خراب چاپ را بشکند)."""
    try:
        return printing.parse_offset(history.get_kv(key, ""))
    except (ValueError, TypeError):
        return 0.0


class SettingsBridge:
    """تنظیمات برنامه برای رابط تازه."""

    def __init__(self, history, main_bridge):
        self.history = history
        self.main = main_bridge

    # ------------------------------------------------------------ خواندن
    def _detected_paper(self):
        try:
            detected = printing.detect_paper_mm((self.main.printer or "").strip())
        except Exception:
            detected = None
        if not detected:
            return None
        try:
            return [float(detected[0]), float(detected[1])]
        except (TypeError, ValueError, IndexError):
            return None

    def state(self):
        history = self.history
        detected = self._detected_paper()
        raw_w = history.get_kv("paper_w_mm", "")
        raw_h = history.get_kv("paper_h_mm", "")
        saved = bool(raw_w and raw_h)
        if saved:
            paper_w, paper_h = raw_w, raw_h
        elif detected:
            paper_w, paper_h = f"{detected[0]:g}", f"{detected[1]:g}"
        else:
            paper_w, paper_h = "", ""
        try:
            font_px = printing.parse_font_px(history.get_kv("print_font_px", str(DEFAULT_FONT_PX)))
        except ValueError:
            font_px = DEFAULT_FONT_PX
        test_text = history.get_kv("test_print_text", DEFAULT_TEST_TEXT) or DEFAULT_TEST_TEXT
        current = theme.current_name()
        return {
            "ok": True,
            "message": "",
            "version": config.APP_VERSION,
            "db_path": history.db_path,
            "printer": (self.main.printer or "").strip(),
            "font_px": font_px,
            "test_text": test_text,
            "default_templates": default_templates.read(history),
            "paper": {"w": paper_w, "h": paper_h, "saved": saved, "detected": detected},
            "canvas": {"w": history.get_kv("preview_canvas_w_mm", ""),
                       "h": history.get_kv("preview_canvas_h_mm", "")},
            # جابه‌جایی کلی چاپ (۱.۶۶.۵۳): صفر/خالی = رفتار قبلی (برگشت با صفر)
            "print_shift": {"x": _shift_value(history, printing.PRINT_SHIFT_X_KEY),
                            "y": _shift_value(history, printing.PRINT_SHIFT_Y_KEY)},
            "ui_zoom": display_zoom(history, "ui_zoom", 75, 150),
            "preview_zoom": display_zoom(history, "preview_zoom", 50, 200),
            # ۱.۶۶.۱۴۰: حالت سبک (سیستم ضعیف) — auto/on/off
            "ui_lite": ui_lite(history),
            "ui_lite_modes": [{"value": value, "label": LITE_LABELS[value]}
                              for value in LITE_MODES],
            "theme": current,
            "themes": [{"name": name, "label": theme.theme_label(name),
                        "swatches": theme_swatches(name), "css": theme_css(name)}
                       for name in theme.theme_names()],
            # ۱.۶۶.۱۳۴: ورود ادمین با کد ۴ رقمیِ گوشی (پیش‌فرض خاموش)
            "admin_token": token_bridge.state(history),
            "witness_enabled": witness_bridge.is_enabled(history),
            "auto_backup_enabled": history.get_kv("auto_backup_enabled", "1") != "0",
            "auto_backup_interval_hours": self._safe_int(
                history.get_kv("auto_backup_interval_hours", "24"), 24, minimum=1),
            # ۱.۴۲.۴: تعداد رویدادهای کارت «پایش خودکار» از همین صفحه تنظیم می‌شود
            "watch_limit": watch_bridge.watch_limit(history),
            # ۱.۴۶.۰: «زیرپوشه‌های این مسیر هم بررسی شوند»
            "watch_recursive": watch_bridge.watch_recursive(history),
            # ۱.۶۶.۳۶ (مورد۱): روش پایش (جدید/فعلی) و سیاست بازیابی (خودکار/دستی)
            "watch_method": watch_bridge.watch_method(history),
            "watch_recovery": watch_bridge.watch_recovery(history),
            # ۱.۴۷.۰: بازهٔ شمارش کارت آمار («روزبه‌روز از صفر»؛ دیفالت ۱ روز)
            "stats_period": history.period_days(),
            "stats_periods": [{"value": value, "label": label}
                              for value, label in storage.PERIOD_CHOICES],
            "backup": {"default_name": backup.default_name(),
                       "dir": os.path.dirname(history.db_path) or "."},
        }

    @staticmethod
    def _safe_int(value, default, minimum=None):
        try:
            number = int(str(value).strip() or default)
        except (TypeError, ValueError):
            number = default
        if minimum is not None and number < minimum:
            number = minimum
        return number

    def canvas_hint(self, paper_w, paper_h, canvas_w="", canvas_h=""):
        """راهنمای زندهٔ «حداقل ابعاد صفحهٔ سفید» — همان متن پنجرهٔ Tk."""
        try:
            lw, lh = _mm(paper_w), _mm(paper_h)
            cw, ch = printing.preview_canvas_mm(lw, lh, _digits(canvas_w), _digits(canvas_h))
        except (ValueError, TypeError):
            return {"ok": False, "message": "ابتدا ابعاد لیبل را وارد کنید"}
        margin = 2 * printing.PREVIEW_MARGIN_MM
        min_w, min_h = lw + margin, lh + margin
        room_x = (cw - lw) / 2
        return {
            "ok": True,
            "message": (f"حداقل {min_w:g} × {min_h:g} — فعلی {cw:g} × {ch:g}"
                        f" (حرکت {room_x:g} میلی‌متر هر طرف)"),
            "min_w": min_w,
            "min_h": min_h,
            "canvas_w": cw,
            "canvas_h": ch,
            "room_x": room_x,
        }

    # ------------------------------------------------------------ نوشتن
    def save(self, payload, role=None):
        """اعتبارسنجی کامل قبل از هر نوشتن؛ بعد ذخیره و اعمال روی درایور.

        `role` (۱.۶۶.۱۳۸): نقشِ کاربرِ نشست — تنظیمِ «ورود ادمین با کد گوشی» فقط
        با نقش `admin` پذیرفته می‌شود. `None` یعنی بررسی نکن (پنجرهٔ Tk و تست‌ها).
        """
        if not isinstance(payload, dict):
            return {"ok": False, "message": "اطلاعات تنظیمات نامعتبر است."}
        if (role is not None and str(role) != "admin"
                and "admin_token_mode" in payload):
            return {"ok": False,
                    "message": "تنظیمِ «ورود ادمین با کد گوشی» فقط با حساب ادمین "
                               "قابل تغییر است."}
        history = self.history
        zoom_values = {}
        try:
            for key, low, high in (("ui_zoom", 75, 150), ("preview_zoom", 50, 200)):
                if key in payload:
                    zoom_values[key] = parse_display_zoom(payload[key], low, high)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        new_lite = None
        lite_changed = False
        if "ui_lite" in payload:
            given = str(payload.get("ui_lite") or "").strip().lower()
            if given and given not in LITE_MODES:
                return {"ok": False,
                        "message": "حالت سبک: فقط «خودکار»، «روشن» یا «خاموش» مجاز است."}
            new_lite = given or "auto"
            lite_changed = new_lite != ui_lite(history)

        new_defaults = None
        if "default_templates" in payload:
            try:
                new_defaults = default_templates.validate(payload["default_templates"])
            except ValueError as exc:
                return {"ok": False, "message": str(exc)}

        try:
            font_px = printing.parse_font_px(_digits(payload.get("font_px")))
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        text = str(payload.get("test_text") or "")
        if not text.strip():
            return {"ok": False, "message": "متن چاپ آزمایشی نمی‌تواند خالی باشد."}
        try:
            width, height = _mm(payload.get("paper_w_mm")), _mm(payload.get("paper_h_mm"))
            printing.build_user_devmode({}, width, height)      # اعتبارسنجی مضاعف
        except (ValueError, TypeError) as exc:
            return {"ok": False, "message": str(exc)}

        name = payload.get("theme")
        theme_changed = False
        if name is not None:
            name = str(name)
            if name not in theme.THEMES:
                return {"ok": False, "message": f"تم «{name}» شناخته‌شده نیست."}
            theme_changed = name != theme.current_name()

        # ۱.۴۶.۰: تیک «زیرپوشه‌ها هم بررسی شوند» — نبودِ کلید یعنی دست‌نزدن به مقدار فعلی
        recursive_changed = False
        new_recursive = None
        if "watch_recursive" in payload:
            new_recursive = watch_bridge.parse_recursive(payload.get("watch_recursive"))
            recursive_changed = new_recursive != watch_bridge.watch_recursive(history)

        # ۱.۶۶.۳۶ (مورد۱): روش پایش — نبودِ کلید یعنی دست‌نزدن؛ خطا یعنی ذخیره نمی‌شود
        new_method = None
        method_changed = False
        if "watch_method" in payload:
            try:
                new_method = watch_bridge.parse_method(payload.get("watch_method"))
            except ValueError as exc:
                return {"ok": False, "message": f"روش پایش: {exc}"}
            method_changed = new_method != watch_bridge.watch_method(history)

        # ۱.۶۶.۱۳۴: روش ورود ادمین با کد گوشی — نبودِ کلید یعنی دست‌نزدن به مقدار فعلی
        new_token_mode = None
        token_changed = False
        if "admin_token_mode" in payload:
            raw = payload.get("admin_token_mode")
            given = str(raw).strip().lower()
            if given and given not in token_bridge.MODES:
                return {"ok": False,
                        "message": "روش ورود ادمین: فقط «خاموش»، «هر دو روش» یا «فقط کد گوشی» مجاز است."}
            new_token_mode = token_bridge.normalize_mode(given)
            # ۱.۶۶.۱۳۶: «فقط کد گوشی» بدون کلید یعنی قفل‌شدنِ ادمین — اجازه نده
            if (new_token_mode == token_bridge.MODE_ONLY
                    and not token_bridge.has_key()):
                return {"ok": False,
                        "message": "حالت «فقط کد گوشی» وقتی فایل admin_key.txt پیدا نشده "
                                   "ذخیره نمی‌شود (وگرنه ورود ادمین قفل می‌شد) — اول کلید "
                                   "را کنار برنامه بگذارید یا «هر دو روش» را انتخاب کنید. "
                                   + token_bridge.key_hint()}
            token_changed = new_token_mode != token_bridge.mode(history)

        # ۱.۶۶.۳۶ (مورد۱): سیاست بازیابی کارهای ناتمام
        new_recovery = None
        recovery_changed = False
        if "watch_recovery" in payload:
            try:
                new_recovery = watch_bridge.parse_recovery(payload.get("watch_recovery"))
            except ValueError as exc:
                return {"ok": False, "message": f"سیاست بازیابی: {exc}"}
            recovery_changed = new_recovery != watch_bridge.watch_recovery(history)

        # ۱.۴۷.۰: بازهٔ شمارش کارت آمار — نبودِ کلید یعنی دست‌نزدن به مقدار فعلی
        new_period = None
        period_changed = False
        if "stats_period" in payload:
            new_period = storage.normalize_period(payload.get("stats_period"))
            period_changed = new_period != history.period_days()

        # ۱.۴۲.۴: «تعداد رویدادهای نمایش» — اگر فرستاده نشده باشد، مقدار فعلی دست نمی‌خورد
        new_watch_limit = None
        if "watch_limit" in payload:
            try:
                new_watch_limit = watch_bridge.parse_watch_limit(payload.get("watch_limit"))
            except ValueError as exc:
                return {"ok": False, "message": f"تعداد رویدادهای نمایش: {exc}"}

        canvas = ("", "")
        raw_cw = _digits(payload.get("canvas_w_mm"))
        raw_ch = _digits(payload.get("canvas_h_mm"))
        if raw_cw or raw_ch:
            try:
                cw, ch = printing.preview_canvas_mm(width, height, raw_cw, raw_ch)
            except ValueError as exc:
                return {"ok": False, "message": str(exc)}
            canvas = (f"{cw:g}", f"{ch:g}")

        shift_updates = {}
        for axis in ("x", "y"):
            key = f"print_shift_{axis}_mm"
            if key in payload:
                try:
                    shift_updates[key] = printing.parse_offset(payload.get(key))
                except ValueError as exc:
                    return {"ok": False, "message": f"جابه‌جایی کلی: {exc}"}

        if theme_changed:
            try:
                theme.set_theme(name)
            except (ValueError, OSError) as exc:
                return {"ok": False, "message": f"ذخیرهٔ تم ناموفق بود: {exc}"}

        if new_defaults is not None:
            for kind, value in new_defaults.items():
                history.set_kv("default_template_" + kind, value)
        for key, value in zoom_values.items():
            history.set_kv(key, str(value))
        if new_lite is not None:
            history.set_kv("ui_lite", new_lite)
        history.set_kv("print_font_px", str(font_px))
        history.set_kv("test_print_text", text)
        history.set_kv("preview_canvas_w_mm", canvas[0])
        history.set_kv("preview_canvas_h_mm", canvas[1])
        for key, value in shift_updates.items():
            history.set_kv(key, f"{value:g}")
        history.set_kv("paper_w_mm", f"{width:g}")
        history.set_kv("paper_h_mm", f"{height:g}")
        if new_watch_limit is not None:
            history.set_kv(watch_bridge.WATCH_LIMIT_KEY, str(new_watch_limit))
        if new_recursive is not None:
            watch_bridge.set_watch_recursive(history, new_recursive)
        if new_method is not None:
            watch_bridge.set_watch_method(history, new_method)
        if new_recovery is not None:
            watch_bridge.set_watch_recovery(history, new_recovery)
        if new_period is not None:
            history.set_period_days(new_period)
        # کلید کلی صفحهٔ «نمونه‌های شاهد» (۱.۴۲.۰) — دسترسی داخل برنامه قابل تنظیم است
        if "witness_enabled" in payload:
            witness_bridge.set_enabled(history, payload.get("witness_enabled"))
        if new_token_mode is not None:
            token_bridge.set_mode(history, new_token_mode)
        if "auto_backup_enabled" in payload:
            history.set_kv("auto_backup_enabled", "1" if payload.get("auto_backup_enabled") else "0")
        if "auto_backup_interval_hours" in payload:
            try:
                hrs = max(1, int(payload.get("auto_backup_interval_hours") or 24))
            except (TypeError, ValueError):
                hrs = 24
            history.set_kv("auto_backup_interval_hours", str(hrs))

        printer = (self.main.printer or "").strip()
        if printer:
            try:
                level = printing.set_custom_paper_size(printer, width, height)
                driver_msg = f" + درایور «{printer}» اعمال شد (سطح {level})"
            except Exception as exc:
                driver_msg = f" — ولی درایور اعمال نشد: {exc}"
        else:
            driver_msg = " (پرینتری انتخاب نشده؛ فقط در برنامه ذخیره شد)"

        data = self.state()
        note = ""
        if recursive_changed:
            note = (" — پایش خودکار دوباره راه افتاد و از حالا زیرپوشه‌ها هم بررسی می‌شوند"
                    if new_recursive else
                    " — پایش خودکار دوباره راه افتاد و دیگر زیرپوشه‌ها بررسی نمی‌شوند")
        if method_changed:
            label = watch_bridge.METHOD_LABELS.get(new_method, new_method)
            if new_method == watch_bridge.METHOD_QUEUE:
                note += (f" — پایش خودکار دوباره راه افتاد و از حالا روش «{label}» "
                         "فعال است؛ برای بازگشت اضطراری همین گزینه را روی «فعلی» بگذارید")
            else:
                note += (f" — پایش خودکار دوباره راه افتاد و از حالا روش «{label}» "
                         "فعال است؛ برای برگشتن به روش جدید دوباره «جدید» را انتخاب کنید")
        if recovery_changed:
            label = watch_bridge.RECOVERY_LABELS.get(new_recovery, new_recovery)
            note += (f" — سیاست بازیابی «{label}» ثبت شد و در اجرای بعدی پایش اعمال "
                     "می‌شود")
        if period_changed:
            note += f" — کارت آمار از حالا «{storage.period_label(new_period)}» را می‌شمارد"
        if token_changed:
            if new_token_mode == token_bridge.MODE_OFF:
                note += " — ورود با کد گوشی خاموش شد؛ فقط رمز ادمین کار می‌کند"
            elif not token_bridge.has_key():
                note += (" — روش ورود ادمین ثبت شد، ولی فایل admin_key.txt پیدا نشد؛ "
                         "تا نگذاشتنِ آن، دکمهٔ «ورود با کد گوشی» کار نمی‌کند")
            else:
                note += f" — {token_bridge.MODE_LABELS.get(new_token_mode, '')}"
        data["stats_period"] = history.period_days()
        if lite_changed:
            note += (" — ⚡ حالت سبک روشن شد؛ افکت‌های سنگین (سایه/بلور/انیمیشن) "
                     "همان لحظه کم می‌شوند" if new_lite in ("on", "auto")
                     else " — حالت سبک خاموش شد")
        data["ui_lite"] = ui_lite(history)
        data["message"] = (f"تنظیمات ذخیره شد — ابعاد لیبل {width:g}×{height:g}mm{driver_msg}"
                           + (" — 🎨 تم عوض شد و همان لحظه اعمال شد" if theme_changed else "")
                           + note)
        if recursive_changed or method_changed:
            data["watch_restart"] = True
        return data

    # ------------------------------------------------------------ پشتیبان
    def _ensure_schema(self):
        """جدول کاربران را در دیتابیس‌های قدیمی/آزمایشی تضمین می‌کند (بدون تغییر داده)."""
        try:
            import auth
            auth.UserStore(self.history.db_path)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass

    def backup_create(self, dest_path):
        self._ensure_schema()
        report = backup.create(self.history.db_path, dest_path)
        if not report.get("ok"):
            return {"ok": False, "message": report.get("message", "پشتیبان ساخته نشد."), "path": ""}
        return {
            "ok": True,
            "message": "پشتیبان ساخته شد.",
            "path": report["path"],
            "summary": backup.describe(report),
            "users": report["users"],
            "history": report["history"],
            "settings": report["settings"],
            "size": report["size"],
        }

    def backup_inspect(self, path):
        report = backup.inspect(path)
        if not report.get("ok"):
            return {"ok": False, "message": report.get("message", "فایل پشتیبان معتبر نیست."),
                    "path": str(path or "")}
        return {
            "ok": True,
            "message": report.get("message", ""),
            "path": str(path or ""),
            "summary": backup.describe(report),
            "users": report["users"],
            "history": report["history"],
            "settings": report["settings"],
            "size": report["size"],
            "mtime_text": jalali.format_datetime(report.get("mtime")),
        }

    def backup_restore(self, path):
        self._ensure_schema()
        report = backup.restore(self.history.db_path, path)
        if not report.get("ok"):
            return {"ok": False, "message": report.get("message", "بازگردانی انجام نشد.")}
        report = dict(report)
        migration_warning = ""
        try:
            storage.PrintHistory(self.history.db_path)
        except (sqlite3.Error, OSError) as exc:
            migration_warning = f" بازگردانی انجام شد اما به‌روزرسانی تاریخچه ناموفق بود: {exc}. برنامه را مجدداً اجرا کنید."
        try:
            # ۱.۶۶.۵۵: در حالت سرور ممکن است فایل محلی نباشد
            report["size"] = (os.path.getsize(self.history.db_path)
                              if os.path.exists(self.history.db_path) else 0)
        except OSError:
            report["size"] = 0
        return {
            "ok": True,
            "message": report.get("message", "بازگردانی انجام شد.") + migration_warning,
            "theme_warning": report.get("theme_warning", ""),
            "safety_path": report.get("safety_path") or "",
            "summary": backup.describe(report),
            "users": report["users"],
            "history": report["history"],
            "settings": report["settings"],
            "size": report.get("size", 0),
        }

    @staticmethod
    def backup_default_name():
        return backup.default_name()
