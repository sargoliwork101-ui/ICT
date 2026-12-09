# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل پایش خودکار پوشهٔ گزارش‌ها برای رابط HTML — بدون ترد اجباری، بدون پرینتر واقعی
# Version: 1.42.1
# -------------------------------------------------------------------
"""همان کاری که `printer_app.start_watch` و `_on_new_file` می‌کنند، برای رابط تازه.

هیچ منطق چاپی این‌جا بازنویسی نشده است: `EventFolderWatcher` فایل تازه را می‌دهد و
`app_core.process_report` با همان پارامترها صدا زده می‌شود (پرینتر، قالب‌ها، فونت‌ها،
آفست جداگانهٔ هر کادر، ابعاد کاغذ، کد کاربر و بخش‌های ضدتکرار). تفاوت فقط این است
که نتیجه به‌جای نوار وضعیت Tk، به‌صورت رویداد به صفحهٔ HTML فرستاده می‌شود.
"""
import os
import threading

import app_core
import config
import jalali
import printing
import watcher

RESULT_LABELS = {
    app_core.RESULT_PRINTED: "چاپ‌شده",
    app_core.RESULT_DUPLICATE: "تکراری",
    app_core.RESULT_FAILED: "ناموفق",
    app_core.RESULT_ERROR: "خطا",
    app_core.RESULT_SKIPPED_EMPTY: "متن خالی",
}

MAX_EVENTS = 500


def _default_factory(folder, on_ready=None, **_kwargs):
    """پایشگر پیش‌فرض: همان `EventFolderWatcher` با تنظیمات `config`."""
    return watcher.EventFolderWatcher(
        folder, on_ready=on_ready,
        poll_interval=config.WATCH_INTERVAL_SEC,
        stable_polls=config.STABLE_POLLS_BEFORE_READY)


class WatchBridge:
    """چرخهٔ عمر پایش + صف رویدادهای قابل‌خواندن از رابط (تازه‌ترین‌ها)."""

    def __init__(self, main_bridge, store, printer_module=None, watcher_factory=None):
        self._main = main_bridge
        self._store = store
        self._printer = printer_module or printing
        self._factory = watcher_factory or _default_factory
        self._watcher = None
        self._watching = False
        self._message = "پایش خودکار هنوز شروع نشده است."
        self._print_lock = threading.Lock()      # دو فایل هم‌زمان نباید روی یک پرینتر بروند
        self._events_lock = threading.Lock()
        self._events = []
        self._seq = 0

    # ------------------------------------------------------------ وضعیت
    def _stats(self):
        return self._main.history.stats()

    def _base(self):
        return {
            "ok": True,
            "message": self._message,
            "watching": self._watching,
            "folder": self._main.folder or "",
            "printer": self._main.printer or "",
            "stats": self._stats(),
            "seq": self._seq,
        }

    def status(self):
        return self._base()

    def events(self, since=0):
        """رویدادهای بعد از `since` (شمارهٔ ترتیب). مکان‌نمای نامعتبر = هیچ رویدادی."""
        try:
            cursor = int(since)
        except (TypeError, ValueError):
            cursor = self._seq
        if cursor < 0:
            cursor = 0
        with self._events_lock:
            fresh = [dict(event) for event in self._events if event["id"] > cursor]
        data = self._base()
        data["events"] = fresh
        return data

    # ------------------------------------------------------------ چرخهٔ عمر
    def start(self, mark_existing=True):
        """شروع پایش؛ مثل Tk: پوشه و پرینتر باید هر دو تنظیم باشند."""
        self.stop()
        folder = (self._main.folder or "").strip()
        printer = (self._main.printer or "").strip()
        if not folder or not os.path.isdir(folder):
            self._message = "پوشهٔ گزارش‌ها تنظیم نشده — پایش خودکار منتظر تنظیمات است"
            return self.status()
        if not printer:
            self._message = "پرینتری انتخاب نشده — پایش خودکار منتظر تنظیمات است"
            return self.status()
        try:
            self._watcher = self._factory(folder, on_ready=self._on_new_file)
            if mark_existing:
                # فایل‌های از قبل موجود چاپ نشوند؛ فقط فایل‌های تازه بعد از راه‌اندازی
                self._watcher.mark_existing()
            self._watcher.start()
        except Exception as exc:
            self._watcher = None
            self._watching = False
            self._message = f"پایش خودکار شروع نشد: {exc}"
            return self.status()
        self._watching = True
        self._message = f"در حال پایش خودکار پوشه: {folder}"
        return self.status()

    def stop(self):
        current, self._watcher = self._watcher, None
        self._watching = False
        if current is not None:
            try:
                current.stop()
            except Exception:
                pass
        self._message = "پایش خودکار متوقف است."
        return self.status()

    def restart(self):
        return self.start(mark_existing=True)

    # ------------------------------------------------------------ پردازش
    def _user_context(self):
        """کد کاربر و بخش‌های ضدتکرارِ همین نشست (از دیتابیس، در لحظهٔ چاپ)."""
        username = self._main.username or ""
        code = self._main.code or ""
        parts = None
        if username:
            try:
                code = self._store.code_for(username) or code
                parts = self._store.dedup_parts_for(username)
            except Exception:
                parts = None
        return username, code, parts

    def _on_new_file(self, path):
        main = self._main
        printer = (main.printer or "").strip()
        templates = main._templates()
        fonts = main._fonts()
        offsets = main._offsets()
        username, code, parts = self._user_context()
        try:
            with self._print_lock:
                result, parsed = app_core.process_report(
                    path, main.history, printer, templates["pass"], templates["fail"],
                    offsets["pass"][0], offsets["pass"][1], main._default_font_px(),
                    fonts["pass"], fonts["fail"], printer_module=self._printer,
                    pass_offset_x_mm=offsets["pass"][0], pass_offset_y_mm=offsets["pass"][1],
                    fail_offset_x_mm=offsets["fail"][0], fail_offset_y_mm=offsets["fail"][1],
                    user=code, username=username, dedup_parts=parts,
                    **main._paper_kwargs(printer))
        except Exception as exc:      # هیچ خطایی نباید ترد پایش را بخواباند
            result, parsed = app_core.RESULT_ERROR, {
                "filename": os.path.basename(str(path)), "error": str(exc)}
        self._push(result, parsed or {}, path)

    def _push(self, result, parsed, path=""):
        filename = parsed.get("filename") or os.path.basename(str(path))
        if result == app_core.RESULT_PRINTED:
            message, ok = f"چاپ شد: {filename}", True
        elif result == app_core.RESULT_DUPLICATE:
            message, ok = f"تکراری — چاپ نشد: {filename}", None
        elif result == app_core.RESULT_FAILED:
            message, ok = f"چاپ ناموفق: {filename} — دوباره تلاش کنید", False
        elif result == app_core.RESULT_SKIPPED_EMPTY:
            message, ok = (f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}", None)
        else:
            message, ok = f"فایل خوانا نبود: {filename}", False
        with self._events_lock:
            self._seq += 1
            event = {
                "id": self._seq,
                "result": result,
                "result_label": RESULT_LABELS.get(result, result),
                "filename": filename,
                "status": parsed.get("status", "") or "",
                "unique_id": parsed.get("unique_id", "") or "",
                "message": message,
                "ok": ok,
                "at_text": jalali.now_text(),
            }
            self._events.append(event)
            if len(self._events) > MAX_EVENTS:
                del self._events[:-MAX_EVENTS]
