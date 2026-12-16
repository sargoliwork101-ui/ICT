# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل تنظیمات درایور و لاگ چاپ برای رابط HTML — بدون tkinter، بدون ویندوز
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان کارهای `printer_app.show_driver_settings` و `open_print_log` با همان توابع `printing`.

هیچ خطایی به رابط نشت نمی‌کند: هر استثنا به پیام فارسی تبدیل می‌شود تا صفحهٔ HTML
هرگز با خطای خام ویندوز روبه‌رو نشود.
"""
import os

import printing

_ACTIONS = {
    "preferences": ("open_printer_preferences", "پنجرهٔ «Printing Preferences» باز شد."),
    "properties": ("open_printer_properties", "پنجرهٔ «خصوصیات پرینتر» باز شد."),
    "test_page": ("print_windows_test_page", "صفحهٔ تست ویندوز برای این پرینتر ارسال شد."),
}
_EMPTY_HINT = "(درایور این مقدارها را به برنامه نمی‌دهد — از دکمه‌های پایین استفاده کنید)"
_NOTE = ("ابعاد لیبل (Paper size) از «تنظیمات ← چاپ و ابعاد» تنظیم می‌شود؛ همان‌جا علاوه بر "
         "برنامه، مستقیماً روی همین درایور هم اعمال می‌شود.")
_NO_PRINTER = "ابتدا پرینتری انتخاب کنید."


class DriverBridge:
    """خلاصهٔ تنظیمات درایور، فرم‌های موجود، پنجره‌های ویندوز و فایل لاگ چاپ."""

    def __init__(self, main_bridge):
        self.main = main_bridge

    def _printer(self):
        return (self.main.printer or "").strip()

    # ------------------------------------------------------------ خواندن
    def summary(self):
        name = self._printer()
        if not name:
            return {"ok": False, "message": _NO_PRINTER, "printer": "", "rows": [], "forms": [],
                    "rows_error": "", "forms_error": "", "empty_hint": "", "note": _NOTE}
        rows, rows_error = [], ""
        try:
            rows = [{"label": str(label), "value": str(value)}
                    for label, value in (printing.get_devmode_summary(name) or [])]
        except Exception as exc:
            rows_error = f"خواندن تنظیمات درایور ناموفق بود: {exc}"
        forms, forms_error = [], ""
        try:
            forms = [str(form) for form in (printing.list_forms(name) or [])]
        except Exception as exc:
            forms_error = f"خواندن فرم‌های درایور ناموفق بود: {exc}"
        return {
            "ok": True,
            "message": "",
            "printer": name,
            "rows": rows,
            "forms": forms,
            "rows_error": rows_error,
            "forms_error": forms_error,
            "empty_hint": _EMPTY_HINT if not rows and not forms else "",
            "note": _NOTE,
        }

    # ------------------------------------------------------------ پنجره‌های ویندوز
    def action(self, name):
        key = str(name or "")
        if key not in _ACTIONS:
            return {"ok": False, "message": f"عملیات «{key}» شناخته‌شده نیست.", "action": key}
        printer = self._printer()
        if not printer:
            return {"ok": False, "message": _NO_PRINTER, "action": key}
        function_name, message = _ACTIONS[key]
        try:
            getattr(printing, function_name)(printer)
        except Exception as exc:
            return {"ok": False, "message": f"اجرای عملیات «{key}» ناموفق بود: {exc}", "action": key}
        return {"ok": True, "message": message, "action": key}

    # ------------------------------------------------------------ لاگ چاپ
    def open_print_log(self):
        """`print_debug.log` را باز می‌کند؛ اگر هنوز ساخته نشده، پوشه‌اش را."""
        try:
            path = printing.debug_log_path()
            exists = os.path.isfile(path)
            opened = printing.open_log_file(path)
        except Exception as exc:
            return {"ok": False, "message": f"باز کردن لاگ ناموفق بود: {exc}", "path": None}
        if exists and opened:
            return {"ok": True, "message": f"فایل لاگ باز شد: {opened}", "path": opened}
        return {"ok": True,
                "message": f"فایل لاگ هنوز ساخته نشده — پوشه‌اش باز شد: {os.path.dirname(path)}",
                "path": None}
