# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل تاریخچهٔ چاپ (جستجو، آمار، خروجی CSV) برای رابط HTML — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان `storage.PrintHistory`؛ پل فقط تاریخ شمسی و برچسب فارسی نتیجه را اضافه می‌کند.

هیچ کوئری یا محاسبه‌ای این‌جا تکرار نشده است: خواندن با `history.history`، آمار با
`history.stats` و نوشتن CSV با `history.export_csv` انجام می‌شود.
"""
import sqlite3
from datetime import datetime

import jalali
import result_labels
import storage

# ۱.۴۵.۰: برچسب‌ها یک منبع واحد دارند (`result_labels`) — «چاپ PASS» در برابر
# «چاپ برگهٔ شاهد» تا دیگر دو واژهٔ گنگ نباشد. برای سازگاری، همین دیکشنری هم
# می‌ماند (تست‌ها/کدهای قدیمی به آن نگاه می‌کنند).
RESULT_LABELS = result_labels.LABELS

DEFAULT_LIMIT = 500
MAX_LIMIT = 100_000


class HistoryBridge:
    """نمای آمادهٔ نمایش از تاریخچهٔ چاپ."""

    def __init__(self, history):
        self.history = history

    # ------------------------------------------------------------ کمکی
    @staticmethod
    def _limit(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return DEFAULT_LIMIT
        return max(1, min(number, MAX_LIMIT))

    @staticmethod
    def _decorate(row):
        item = dict(row)
        item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
        info = result_labels.history_item(
            row.get("result"), row.get("test_status") or row.get("status"))
        item["result_label"] = info["label"] or (row.get("result") or "")
        # ۱.۶۶.۴۱ (درخواست صاحب پروژه): چاپِ تکراریِ تأییدشده باید در تاریخچه
        # روشن بگوید «پرینت شده اما با تأیید سرپرست».
        if "با تأیید سرپرست" in str(row.get("detail") or ""):
            item["result_label"] = f"{item['result_label']} — با تأیید سرپرست"
        item["result_hint"] = info["hint"]
        item["result_tone"] = info["tone"]
        return item

    # ------------------------------------------------------------ خواندن
    def list(self, search="", limit=DEFAULT_LIMIT, days=None):
        query = str(search or "").strip()
        days_val = None
        if days is not None and str(days).strip() != "":
            try:
                days_val = max(0, int(days))
            except (TypeError, ValueError):
                days_val = None
        rows = self.history.history(limit=self._limit(limit), search=query, days=days_val)
        out = [self._decorate(row) for row in rows]
        return {
            "ok": True,
            "message": "",
            "rows": out,
            "legend": result_labels.legend(),
            "count": len(out),
            "query": query,
            "days": days_val if days_val is not None else 0,
            "stats": self.history.stats(days=self.history.period_days()),
            "stats_period": self._period(),
        }

    def barcode(self, barcode):
        value = str(barcode or "").strip()
        rows = [self._decorate(row) for row in self.history.history_for_serial(value)]
        return {"ok": True, "rows": rows, "count": len(rows), "query": value,
                "barcode_mode": True, "stats": self.history.stats(days=self.history.period_days()),
                "stats_period": self._period()}

    def fail_lines(self, barcode):
        """گزارش خطاهای یکتا برای یک بارکد؛ دورهای تکراری در یک ردیف ادغام می‌شوند."""
        value = str(barcode or "").strip()
        raw_count = len(self.history.fail_lines_for_serial(value))
        out = []
        for row in self.history.unique_fail_lines_for_serial(value):
            item = dict(row)
            item["run_text"] = storage.fail_run_text(item)
            out.append(item)
        return {"ok": True, "rows": out, "count": len(out),
                "total_count": raw_count, "query": value}

    def _period(self):
        """۱.۴۷.۰: بازهٔ شمارش کارت‌ها (پیش‌فرض: از نیمه‌شب امروز)."""
        days = self.history.period_days()
        return {"days": days, "label": storage.period_label(days),
                "choices": [{"value": value, "label": label}
                            for value, label in storage.PERIOD_CHOICES]}

    def stats(self):
        return {"ok": True, "message": "",
                "stats": self.history.stats(days=self.history.period_days()),
                "stats_period": self._period()}

    # ------------------------------------------------------------ خروجی
    def export_csv(self, path):
        path = str(path or "").strip()
        if not path:
            return {"ok": False, "message": "مسیر فایل انتخاب نشد.", "path": "", "rows": 0}
        try:
            rows = len(self.history.history(limit=MAX_LIMIT))
            self.history.export_csv(path)
        except (OSError, sqlite3.Error, ValueError) as exc:
            return {"ok": False, "message": f"خروجی CSV ساخته نشد: {exc}", "path": path, "rows": 0}
        return {"ok": True, "message": f"تاریخچه در فایل زیر ذخیره شد:\n{path}",
                "path": path, "rows": rows}

    def clear(self):
        """۱.۵۱.۰: پاک‌کردن کامل تاریخچهٔ چاپ (فقط ادمین)."""
        try:
            removed = self.history.clear_history()
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"پاک‌کردن تاریخچه ناموفق بود: {exc}"}
        return {"ok": True, "removed": removed, "message": f"تاریخچه پاک شد ({removed} ردیف)."}

    @staticmethod
    def default_export_name():
        """نام پیشنهادی فایل خروجی با تاریخ و ساعت."""
        return f"print_history_{datetime.now():%Y%m%d_%H%M%S}.csv"
