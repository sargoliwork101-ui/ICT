# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل پایش خودکار پوشهٔ گزارش‌ها برای رابط HTML — بدون ترد اجباری، بدون پرینتر واقعی
# Version: 1.48.0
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
import result_labels
import storage
import watcher
import witness_bridge

# ۱.۴۵.۰: برچسب‌های نتیجه از یک منبع واحد می‌آیند (`result_labels`) تا با
# تاریخچه و رابط Tk یکی باشند. این نام برای سازگاری نگه داشته شده است.
RESULT_LABELS = result_labels.LABELS

MAX_EVENTS = 500

# ۱.۴۲.۴: تعداد رویدادهای نمایش‌داده‌شده در کارت «پایش خودکار» از «⚙ تنظیمات» می‌آید
# (درخواست صاحب پروژه: «تعداد اینو بیار توی صفحهٔ تنظیمات»). پیش‌فرض همان ۱۵.
# ۱.۴۶.۰: «زیرپوشه‌های همین پوشه هم بررسی شوند» (تیک تنظیمات)
WATCH_RECURSIVE_KEY = "watch_recursive"

WATCH_LIMIT_KEY = "watch_event_limit"
WATCH_LIMIT_DEFAULT = 15
WATCH_LIMIT_MIN = 5
WATCH_LIMIT_MAX = 100


import logging

logger = logging.getLogger(__name__)

def parse_watch_limit(value):
    """«تعداد رویدادهای نمایش» → عدد معتبر (۵ تا ۱۰۰)؛ ارقام فارسی هم پذیرفته می‌شود.

    خالی = پیش‌فرض (۱۵). در خطا ValueError با پیام فارسی (قاعدهٔ بقیهٔ تنظیمات).
    """
    raw = printing.normalize_digits(value)
    if not raw:
        return WATCH_LIMIT_DEFAULT
    try:
        number = int(float(raw.replace("٬", "").replace(",", ".")))
    except (TypeError, ValueError):
        raise ValueError(f"تعداد رویدادهای نمایش «{value}» عدد معتبری نیست")
    if not (WATCH_LIMIT_MIN <= number <= WATCH_LIMIT_MAX):
        raise ValueError(f"تعداد رویدادهای نمایش باید بین {jalali.fa_digits(WATCH_LIMIT_MIN)} "
                         f"تا {jalali.fa_digits(WATCH_LIMIT_MAX)} باشد")
    return number


def watch_limit(history):
    """تعداد فعلی رویدادهای نمایش (از kv؛ پیش‌فرض ۱۵)."""
    try:
        return parse_watch_limit(history.get_kv(WATCH_LIMIT_KEY, ""))
    except (ValueError, TypeError):
        return WATCH_LIMIT_DEFAULT


_TRUE_WORDS = {"1", "true", "on", "yes", "y", "بله", "روشن"}


def parse_recursive(value):
    """مقدار تیک «زیرپوشه‌ها هم بررسی شوند» → بولین.

    رابط وب ممکن است ``True``، ``"on"``، ``"1"`` یا (اگر تیک برداشته شد) ``""``
    بفرستد؛ همه یک‌جا فهمیده می‌شوند.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in _TRUE_WORDS


def watch_recursive(history):
    """آیا پایش خودکار زیرپوشه‌ها را هم می‌گردد؟ (kv؛ پیش‌فرض خاموش)"""
    try:
        return parse_recursive(history.get_kv(WATCH_RECURSIVE_KEY, ""))
    except Exception:
        return False


def set_watch_recursive(history, value):
    """ذخیرهٔ تیک «زیرپوشه‌ها» — رشتهٔ «1» یا خالی (هم‌شکل بقیهٔ kvها)."""
    on = parse_recursive(value)
    history.set_kv(WATCH_RECURSIVE_KEY, "1" if on else "")
    return on


def _default_factory(folder, on_ready=None, recursive=False, **_kwargs):
    """پایشگر پیش‌فرض: همان `EventFolderWatcher` با تنظیمات `config`."""
    return watcher.EventFolderWatcher(
        folder, on_ready=on_ready,
        poll_interval=config.WATCH_INTERVAL_SEC,
        stable_polls=config.STABLE_POLLS_BEFORE_READY,
        recursive=bool(recursive))


class WatchBridge:
    """چرخهٔ عمر پایش + صف رویدادهای قابل‌خواندن از رابط (تازه‌ترین‌ها)."""

    def __init__(self, main_bridge, store, printer_module=None, watcher_factory=None,
                 witness_bridge=None):
        self._main = main_bridge
        self._store = store
        self._printer = printer_module or printing
        self._factory = watcher_factory or _default_factory
        # ۱.۴۴.۰: تطبیق «بارکد روی برد» با بارکد قطعهٔ نمونه‌های شاهد
        self.witness_bridge = witness_bridge
        self._watcher = None
        self._watching = False
        self._message = "پایش خودکار هنوز شروع نشده است."
        self._print_lock = threading.Lock()      # دو فایل هم‌زمان نباید روی یک پرینتر بروند
        self._events_lock = threading.Lock()
        self._events = []
        self._seq = 0

    # ------------------------------------------------------------ وضعیت
    def _stats(self):
        # ۱.۴۷.۰: شمارش در «بازهٔ کارت آمار» (پیش‌فرض: از نیمه‌شب امروز)
        history = self._main.history
        return history.stats(days=history.period_days())

    def _base(self):
        return {
            "ok": True,
            "message": self._message,
            "watching": self._watching,
            "folder": self._main.folder or "",
            "printer": self._main.printer or "",
            "stats": self._stats(),
            # ۱.۴۵.۰ (مورد ۳ درخواست): «ناموفق» چه چیزی را می‌شمارد؟
            "stats_info": result_labels.stats_info(self._stats()),
            # ۱.۴۶.۰: آیا زیرپوشه‌ها هم پایش می‌شوند؟ (کارت پایش و تنظیمات)
            "recursive": watch_recursive(self._main.history),
            # ۱.۴۷.۰: بازهٔ شمارش کارت آمار (۱ روز / ۷ روز / ۳۰ روز / همه)
            "stats_period": self._stats_period(),
            "seq": self._seq,
            "limit": watch_limit(self._main.history),
        }

    def _stats_period(self):
        history = self._main.history
        days = history.period_days()
        return {"days": days, "label": storage.period_label(days),
                "choices": [{"value": value, "label": label}
                            for value, label in storage.PERIOD_CHOICES]}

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
        recursive = watch_recursive(self._main.history)
        try:
            self._watcher = self._factory(folder, on_ready=self._on_new_file,
                                          recursive=recursive)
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
        where = " و زیرپوشه‌های آن" if recursive else ""
        self._message = f"در حال پایش خودکار پوشه: {folder}{where}"
        return self.status()

    def stop(self):
        current, self._watcher = self._watcher, None
        self._watching = False
        if current is not None:
            try:
                current.stop()
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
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

    def _witness_store(self):
        """انبار نمونه‌های شاهد — فقط اگر صفحه روشن باشد (وگرنه تطبیقی انجام نمی‌شود)."""
        bridge = self.witness_bridge
        if bridge is None:
            return None
        try:
            if not witness_bridge.is_enabled(self._main.history):
                return None
            return bridge.store
        except Exception:
            return None

    def _on_new_file(self, path):
        main = self._main
        printer = (main.printer or "").strip()
        templates = main._templates()
        fonts = main._fonts()
        styles = main._styles()          # ۱.۴۵.۰: سبک متن هر کادر
        offsets = main._offsets()
        username, code, parts = self._user_context()
        try:
            with self._print_lock:
                result, parsed = app_core.process_report(
                    path, main.history, printer, templates["pass"], templates["fail"],
                    offsets["pass"][0], offsets["pass"][1], main._default_font_px(),
                    fonts["pass"], fonts["fail"],
                    pass_style=styles["pass"], fail_style=styles["fail"],
                    pass_render_mode=main.history.get_kv("pass_render_mode", "text"),
                    fail_render_mode=main.history.get_kv("fail_render_mode", "text"),
                    pass_elements=main.history.get_kv("pass_elements", ""),
                    fail_elements=main.history.get_kv("fail_elements", ""),
                    printer_module=self._printer,
                    pass_offset_x_mm=offsets["pass"][0], pass_offset_y_mm=offsets["pass"][1],
                    fail_offset_x_mm=offsets["fail"][0], fail_offset_y_mm=offsets["fail"][1],
                    user=code, username=username, dedup_parts=parts,
                    witness_store=self._witness_store(),
                    witness_default_font_px=main._default_font_px(),
                    datetime_mode=main.datetime_mode(),
                    **main._paper_kwargs(printer))
        except Exception as exc:      # هیچ خطایی نباید ترد پایش را بخواباند
            result, parsed = app_core.RESULT_ERROR, {
                "filename": os.path.basename(str(path)), "error": str(exc)}
        self._push(result, parsed or {}, path)

    def _push(self, result, parsed, path=""):
        filename = parsed.get("filename") or os.path.basename(str(path))
        if result == app_core.RESULT_WITNESS:
            # ۱.۴۴.۰: «این برد نمونهٔ شاهد است» — از بارکد روی برد شناخته شد
            witness_code = parsed.get("witness_code", "")
            message, ok = f"برگهٔ شاهد «{witness_code}» چاپ شد: {filename}", True
        elif result == app_core.RESULT_PRINTED:
            message, ok = f"چاپ شد: {filename}", True
        elif result == app_core.RESULT_DUPLICATE:
            message, ok = f"تکراری — چاپ نشد: {filename}", None
        elif result == app_core.RESULT_FAILED:
            detail = parsed.get("print_error") or (parsed.get("detail") if parsed.get("witness_code") else "")
            message = f"چاپ ناموفق: {filename} — {detail}" if detail else f"چاپ ناموفق: {filename} — دوباره تلاش کنید"
            if detail:
                message += " — قبل از تلاش دوباره تعداد نسخه‌های ارسال‌شده را بررسی کنید"
            ok = False
        elif result == app_core.RESULT_SKIPPED_EMPTY:
            message, ok = (f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}", None)
        else:
            message, ok = f"فایل خوانا نبود: {filename}", False
        with self._events_lock:
            self._seq += 1
            info = result_labels.item(result)
            event = {
                "id": self._seq,
                "result": result,
                "result_label": info["label"] or result,
                "result_hint": info["hint"],
                "result_tone": info["tone"],
                "filename": filename,
                "status": parsed.get("status", "") or "",
                "unique_id": parsed.get("unique_id", "") or "",
                "witness_code": parsed.get("witness_code", "") or "",
                "message": message,
                "ok": ok,
                "at_text": jalali.now_text(),
            }
            self._events.append(event)
            if len(self._events) > MAX_EVENTS:
                del self._events[:-MAX_EVENTS]
