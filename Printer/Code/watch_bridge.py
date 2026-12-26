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
import time

import app_core
import config
import jalali
import print_reasons
import printing
import result_labels
import storage
import watch_job_queue
import watch_queue_worker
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

# ۱.۶۶.۳۶ (مورد۱ فایل ایده‌ها): انتخاب «روش جدید» و «روش فعلی» در تنظیمات.
# پیش‌فرض روش جدید است تا در صورت مشکل بتوان به روش قبلی برگشت (بازگشت اضطراری).
WATCH_METHOD_KEY = "watch_method"
METHOD_QUEUE = "queue"        # روش جدید: ثبت سریع در صف پایدار + پردازش جداگانه
METHOD_INLINE = "inline"      # روش فعلی: پردازش و چاپ همان لحظهٔ رویداد (بدون تغییر)
METHOD_LABELS = {
    METHOD_QUEUE: "جدید — صف پایدار",
    METHOD_INLINE: "فعلی — پردازش مستقیم",
}

# ۱.۶۶.۳۶: سیاست بازیابی کارهای ناتمام بعد از بسته‌شدن برنامه (مورد۱، بند بازیابی)
WATCH_RECOVERY_KEY = "watch_recovery"
RECOVERY_AUTO = "auto"        # پیش‌فرض: دوباره در صف — ممکن است چاپ تکراری بدهد
RECOVERY_MANUAL = "manual"    # فقط «نامطمئن»؛ بدون تصمیم کاربر چیزی چاپ نمی‌شود
RECOVERY_LABELS = {
    RECOVERY_AUTO: "خودکار (پیش‌فرض — با خطر چاپ تکراری)",
    RECOVERY_MANUAL: "دستی — هر مورد با تصمیم کاربر",
}

_METHOD_ALIASES = {
    "queue": METHOD_QUEUE, "new": METHOD_QUEUE, "1": METHOD_QUEUE,
    "جدید": METHOD_QUEUE, "صف": METHOD_QUEUE, "صف پایدار": METHOD_QUEUE,
    "inline": METHOD_INLINE, "old": METHOD_INLINE, "0": METHOD_INLINE,
    "فعلی": METHOD_INLINE, "مستقیم": METHOD_INLINE, "پردازش مستقیم": METHOD_INLINE,
}
_RECOVERY_ALIASES = {
    "auto": RECOVERY_AUTO, "1": RECOVERY_AUTO, "خودکار": RECOVERY_AUTO,
    "manual": RECOVERY_MANUAL, "0": RECOVERY_MANUAL, "دستی": RECOVERY_MANUAL,
}


def parse_method(value):
    """مقدار «روش پایش» → `queue` یا `inline`؛ خالی = پیش‌فرض (جدید).

    نامعتبر → ValueError با پیام فارسی (قاعدهٔ بقیهٔ تنظیمات).
    """
    if isinstance(value, bool):
        value = "queue" if value else "inline"
    raw = str(value or "").strip().lower()
    if not raw:
        return METHOD_QUEUE
    if raw in _METHOD_ALIASES:
        return _METHOD_ALIASES[raw]
    raise ValueError("روش پایش باید «جدید» (صف پایدار) یا «فعلی» (پردازش مستقیم) باشد")


def watch_method(history):
    """روش انتخابی پایش (kv؛ پیش‌فرض روش جدید)."""
    try:
        return parse_method(history.get_kv(WATCH_METHOD_KEY, ""))
    except (ValueError, TypeError):
        return METHOD_QUEUE


def set_watch_method(history, value):
    """ذخیرهٔ روش پایش؛ مقدار برگشتی = روشِ ثبت‌شده."""
    method = parse_method(value)
    history.set_kv(WATCH_METHOD_KEY, method)
    return method


def parse_recovery(value):
    """مقدار «سیاست بازیابی» → `auto` یا `manual`؛ خالی = پیش‌فرض (خودکار)."""
    if isinstance(value, bool):
        value = RECOVERY_AUTO if value else RECOVERY_MANUAL
    raw = str(value or "").strip().lower()
    if not raw:
        return RECOVERY_AUTO
    if raw in _RECOVERY_ALIASES:
        return _RECOVERY_ALIASES[raw]
    raise ValueError("سیاست بازیابی باید «خودکار» یا «دستی» باشد")


def watch_recovery(history):
    """سیاست بازیابی انتخابی (kv؛ پیش‌فرض خودکار)."""
    try:
        return parse_recovery(history.get_kv(WATCH_RECOVERY_KEY, ""))
    except (ValueError, TypeError):
        return RECOVERY_AUTO


def set_watch_recovery(history, value):
    """ذخیرهٔ سیاست بازیابی؛ مقدار برگشتی = سیاستِ ثبت‌شده."""
    policy = parse_recovery(value)
    history.set_kv(WATCH_RECOVERY_KEY, policy)
    return policy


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
                 witness_bridge=None, queue_db_path=None):
        self._main = main_bridge
        self._store = store
        self._printer = printer_module or printing
        self._factory = watcher_factory or _default_factory
        # ۱.۴۴.۰: تطبیق «بارکد روی برد» با بارکد قطعهٔ نمونه‌های شاهد
        self.witness_bridge = witness_bridge
        # ۱.۶۶.۳۶ (مورد۱): زیرساخت روش جدید — مسیر صف برای تست‌ها قابل تزریق است
        self._queue_db_path = queue_db_path
        self._queue_db = None       # بعد از اولین شروعِ روش جدید پر می‌شود
        self._queue = None          # فقط در روش جدید برای enqueue ساخته می‌شود
        self._worker = None
        self._method = None         # روشِ فعالِ همین اجرا (در start خوانده می‌شود)
        self._watcher = None
        self._watching = False
        self._message = "پایش خودکار هنوز شروع نشده است."
        self._print_lock = threading.Lock()      # دو فایل هم‌زمان نباید روی یک پرینتر بروند
        self._events_lock = threading.Lock()
        self._events = []
        self._seq = 0
        # ۱.۶۶.۸۳: زمان‌بندِ واحدِ «فایل ناقص» — یک ترد برای همهٔ انتظارها،
        # نه یک تایمر/ترد برای هر فایل (روشِ برنامه‌های دائم‌کار).
        self._retry_lock = threading.Lock()
        self._retry_event = threading.Event()
        self._retry_stop = threading.Event()
        self._retry_items = []          # [(due_monotonic, path, signature)]
        self._retry_thread = None
        # ۱.۶۶.۱۴۲: «بعد از دو چاپ هنگ می‌کند» — کارِ سنگینِ دیتابیس در هر پرسشِ
        # ۲ ثانیه‌ای تکرار می‌شد (شمارش آمار + شمارش صف) و روی سیستم ضعیف صفِ
        # درخواست‌ها روی هم تلنبار می‌شد. حالا نتیجهٔ همین دو تا ۱٫۵ ثانیه کش
        # می‌شود و با رسیدن رویداد تازه باطل می‌گردد.
        self._stats_cache = (0.0, None)
        self._queue_cache = (0.0, None)
        self._stats_ttl = 1.5
        # ۱.۶۶.۱۴۲: پرچمِ «الان مشغول چاپ» — اگر درایور/اسپولر گیر کند، کاربر
        # می‌فهمد برنامه هنگ نکرده و چاپ در جریان است (با شمارش ثانیه).
        self._print_started = None
        self._print_job = ""
        # نگهبانِ پایش: اگر حلقه بمیرد، خودش دوباره راهش می‌اندازد
        self._guard_thread = None
        self._guard_stop = threading.Event()
        self._restarts = 0
        self._last_guard_error = ""
        # ۱.۶۶.۱۴۳: تأخیر واقعیِ «فایل کامل شد ← پردازش/چاپ» برای نمایش در کارت
        self._last_latency_ms = 0.0

    # ------------------------------------------------------------ وضعیت
    def _stats(self):
        # ۱.۴۷.۰: شمارش در «بازهٔ کارت آمار» (پیش‌فرض: از نیمه‌شب امروز)
        # ۱.۶۶.۱۴۲: کشِ کوتاه — پرسشِ ۲ ثانیه‌ای نباید هر بار جدول را بشمارد
        now = time.monotonic()
        at, cached = self._stats_cache
        if cached is not None and (now - at) < self._stats_ttl:
            return dict(cached)
        history = self._main.history
        value = history.stats(days=history.period_days())
        self._stats_cache = (now, dict(value))
        return dict(value)

    def invalidate_caches(self):
        """۱.۶۶.۱۴۲: باطل‌کردن کش آمار/صف (بعد از رویداد تازه یا تغییر تنظیمات)."""
        self._stats_cache = (0.0, None)
        self._queue_cache = (0.0, None)

    def _queue_status_cached(self):
        """۱.۶۶.۱۴۲: همان `_queue_status` با کش کوتاه (شمارش صفِ هر ۲ ثانیه)."""
        now = time.monotonic()
        at, cached = self._queue_cache
        if cached is not None and (now - at) < self._stats_ttl:
            return cached
        value = self._queue_status()
        self._queue_cache = (now, value)
        return value

    def _preparing(self):
        """۱.۶۶.۱۴۱: اسکنِ اولیهٔ پوشه (علامت‌گذاری فایل‌های موجود) در جریان است؟

        روشن‌بودن این پرچم یعنی هنوز هیچ فایلی «تازه» اعلام نمی‌شود؛ پس کاربر
        باید بداند باید منتظر بماند.
        """
        return bool(getattr(self._watcher, "marking", False))

    def _printing_state(self):
        """۱.۶۶.۱۴۲: آیا چاپی همین حالا در جریان است و چند ثانیه طول کشیده؟

        اگر بیش از ۳ ثانیه شود، پیام روشن می‌گوید «چاپ در جریان است» تا کاربر
        فکر نکند برنامه هنگ کرده است (گیرِ اسپولر/درایور با این پیام از «هنگ»
        قابل تفکیک می‌شود).
        """
        started = getattr(self, "_print_started", None)
        if started is None:
            return {"active": False, "seconds": 0.0, "label": ""}
        seconds = max(0.0, time.monotonic() - started)
        if seconds < 3.0:
            return {"active": False, "seconds": seconds, "label": ""}
        job_name = getattr(self, "_print_job", "") or ""
        job = f" ({job_name})" if job_name else ""
        return {"active": True, "seconds": seconds,
                "label": f"در حال چاپ{job} — {int(seconds)} ثانیه؛ "
                         f"لطفاً منتظر بمانید…"}

    def _busy(self, queue=None):
        """وضعیتِ «مشغول» برای نوارِ «لطفاً منتظر بمانید…» در رابط.

        خروجی: ``{"active": bool, "kind": "preparing"|"queue"|"", "label": str,
        "pending": int, "running": int}`` — همیشه یک شکل ثابت دارد تا تست ساده باشد.
        """
        idle = {"active": False, "kind": "", "label": "", "pending": 0, "running": 0}
        printing = self._printing_state()
        if printing["active"]:
            return {"active": True, "kind": "printing", "pending": 0, "running": 1,
                    "label": printing["label"]}
        if self._preparing():
            return {"active": True, "kind": "preparing", "pending": 0, "running": 0,
                    "label": "در حال آماده‌سازی پوشهٔ گزارش‌ها — لطفاً منتظر بمانید…"}
        if not queue:
            return idle
        running = int(queue.get("running") or 0)
        pending = int(queue.get("pending") or 0)
        uncertain = int(queue.get("uncertain") or 0)
        printing = self._printing_state()
        if printing["active"]:
            return {"active": True, "kind": "printing", "pending": 0,
                    "running": 1, "label": printing["label"]}
        if running > 0:
            return {"active": True, "kind": "queue", "pending": pending,
                    "running": running,
                    "label": f"در حال چاپ گزارش جدید ({running} مورد) — لطفاً منتظر بمانید…"}
        if pending > 0:
            return {"active": True, "kind": "queue", "pending": pending,
                    "running": 0,
                    "label": f"{pending} گزارش در صف چاپ است — لطفاً منتظر بمانید…"}
        if uncertain > 0:
            return {"active": True, "kind": "queue", "pending": pending,
                    "running": 0,
                    "label": f"{uncertain} کارِ نامطمئن در صف منتظر تصمیم شماست"}
        return idle

    def _base(self):
        queue = self._queue_status_cached()
        message = self._message
        if self._watching and not self._preparing():
            stuck = self._printing_state()
            if stuck["active"]:
                message = stuck["label"]
            watcher_error = str(getattr(self._watcher, "last_error", "") or "")
            if watcher_error:
                message = f"{self._message} — آخرین خطای پایش: {watcher_error}"
        if self._preparing():
            # ۱.۶۶.۱۴۱: تا اسکن تمام نشود، «در حال پایش» گمراه‌کننده است
            message = "در حال آماده‌سازی پوشهٔ گزارش‌ها — لطفاً منتظر بمانید…"
        return {
            "ok": True,
            "message": message,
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
            # ۱.۶۶.۳۶ (مورد۱): روشِ انتخابی + سیاست بازیابی + وضعیت صف (اگر روش جدید)
            "method": watch_method(self._main.history),
            "method_label": METHOD_LABELS.get(watch_method(self._main.history),
                                              watch_method(self._main.history)),
            "recovery_policy": watch_recovery(self._main.history),
            "recovery_label": RECOVERY_LABELS.get(watch_recovery(self._main.history),
                                                  watch_recovery(self._main.history)),
            "queue": queue,
            # ۱.۶۶.۱۴۱ (درخواست صاحب پروژه): «اگر قراره چیزی چاپ نشه یا اجرا نشه،
            # یک «لطفاً منتظر بمانید» بیاید بالا که کاربر بدونه باید منتظر باشه»
            "preparing": self._preparing(),
            "busy": self._busy(queue),
            # ۱.۶۶.۱۴۲: سلامتِ پایش — «پایش پوشه مشکل دارد؟» از همین‌جا معلوم می‌شود
            "health": self.health(),
            # ۱.۶۶.۱۴۳: تأخیرِ آخرین رویداد (میلی‌ثانیه) — پایش سریع، نه با انتظار
            "latency_ms": round(float(getattr(self, "_last_latency_ms", 0.0) or 0.0), 1),
        }

    def _stats_period(self):
        history = self._main.history
        days = history.period_days()
        return {"days": days, "label": storage.period_label(days),
                "choices": [{"value": value, "label": label}
                            for value, label in storage.PERIOD_CHOICES]}

    def health(self):
        """۱.۶۶.۱۴۲: وضعیت سلامتِ پایش — زنده؟ خطای آخر؟ چند بار ری‌استارت شد؟"""
        watcher_obj = self._watcher
        alive = bool(getattr(watcher_obj, "alive", watcher_obj is not None))
        return {
            "watching": bool(self._watching),
            "alive": alive,
            "last_error": str(getattr(watcher_obj, "last_error", "") or ""),
            "last_poll_ms": round(float(getattr(watcher_obj, "last_poll_ms", 0.0) or 0.0), 1),
            "restarts": int(getattr(self, "_restarts", 0) or 0),
            "guard_error": getattr(self, "_last_guard_error", ""),
            "printing": self._printing_state()["active"],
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
        recursive = watch_recursive(self._main.history)
        # ۱.۶۶.۳۶ (مورد۱): روشِ انتخابیِ همین اجرا — تا رویدادها با همان روش بروند
        self._method = watch_method(self._main.history)
        try:
            self._watcher = self._factory(folder, on_ready=self._on_new_file,
                                          recursive=recursive)
            if mark_existing:
                # فایل‌های از قبل موجود چاپ نشوند؛ فقط فایل‌های تازه بعد از راه‌اندازی
                # ۱.۶۶.۱۴۰: در پس‌زمینه — اسکن پوشهٔ بزرگ «ورود/تازه‌سازی» را قفل نمی‌کند
                starter = getattr(self._watcher, "mark_existing_async", None)
                if callable(starter):
                    starter()
                else:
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
        # ۱.۶۶.۳۶ (مورد۱): روش جدید ← صف + کارگرِ جدا؛ روش فعلی ← همان مسیر قدیمی
        self._start_queue()
        self._start_guard()          # ۱.۶۶.۱۴۲: نگهبانِ پایش
        return self.status()

    # ------------------------------------------------------------ نگهبانِ پایش (۱.۶۶.۱۴۲)
    GUARD_INTERVAL_SEC = 5.0

    def _start_guard(self):
        """تردِ نگهبان: هر ۵ ثانیه یک نگاه — اگر حلقهٔ پایش مرده بود، زنده‌اش می‌کند."""
        self._guard_stop.clear()
        if self._guard_thread is not None and self._guard_thread.is_alive():
            return
        self._guard_thread = threading.Thread(target=self._guard_loop, daemon=True,
                                              name="watch-guard")
        self._guard_thread.start()

    def _guard_loop(self):
        while not self._guard_stop.wait(self.GUARD_INTERVAL_SEC):
            try:
                self._guard_tick()
            except Exception as exc:      # نگهبان خودش نباید بمیرد
                self._last_guard_error = f"{type(exc).__name__}: {exc}"
                logger.debug("guard tick failed", exc_info=True)

    def _guard_tick(self):
        """یک بررسی نگهبان؛ اگر پایش مرده بود دوباره راهش می‌اندازد (بدون اسکن اولیه).

        خروجی: ``True`` اگر همین حالا ری‌استارت شد.
        """
        watcher_obj = self._watcher
        if not self._watching or watcher_obj is None:
            return False
        if bool(getattr(watcher_obj, "alive", True)):
            return False
        try:
            watcher_obj.start()
        except Exception as exc:
            self._last_guard_error = f"{type(exc).__name__}: {exc}"
            logger.debug("watcher restart failed", exc_info=True)
            return False
        self._restarts += 1
        self._last_guard_error = ""
        self._message = ("پایشِ پوشه از کار افتاده بود و دوباره راه‌اندازی شد "
                         f"({self._restarts} بار) — پوشه و پرینتر را بررسی کنید")
        self.invalidate_caches()
        return True

    # ------------------------------------------------------------ روش جدید (صف)
    def _start_queue(self):
        """بر اساس روشِ انتخابی: صف و کارگر را بساز یا رها کن؛ پیام وضعیت را بگو."""
        self._worker = None
        if self._method != METHOD_QUEUE:
            # روش فعلی: هیچ صفی در کار نیست؛ `_queue_db` برای نمایشِ کارهای
            # باقی‌مانده از اجرای قبلی حفظ می‌شود.
            self._queue = None
            return
        if self._queue_db is None:
            self._queue_db = self._resolve_queue_db()
        try:
            self._queue = watch_job_queue.WatchJobQueue(self._queue_db)
        except Exception as exc:
            self._queue = None
            self._message += f" — صف پایدار ساخته نشد: {exc}"
            return
        try:
            self._worker = watch_queue_worker.WatchQueueWorker(
                self._queue_db, process=self._worker_process,
                policy=watch_recovery(self._main.history))
            result = self._worker.start()
        except Exception as exc:
            self._worker = None
            self._message += f" — کارگر صف شروع نشد: {exc}"
            return
        if not result.get("ok"):
            self._message += f" — {result.get('message')}"
        elif result.get("requeued"):
            count = jalali.fa_digits(result["requeued"])
            if watch_recovery(self._main.history) == RECOVERY_MANUAL:
                self._message += (f" — {count} کار ناتمام «نامطمئن» شد؛ "
                                  "بدون تصمیم شما چاپ نمی‌شود")
            else:
                self._message += (f" — {count} کار ناتمام دوباره در صف رفت — "
                                  "خطر چاپ تکراری")

    def _resolve_queue_db(self):
        """مسیر دیتابیس صف: کنارِ دیتابیسِ همین نشست (تست‌ها = پوشهٔ موقت،
        برنامهٔ واقعی = `%APPDATA%\\ICTPrinter`)؛ تزریق صریح مقدم است."""
        if self._queue_db_path:
            return self._queue_db_path
        try:
            base = os.path.dirname(os.path.abspath(self._main.history.db_path))
        except (AttributeError, TypeError, ValueError):
            base = ""
        if base:
            return os.path.join(base, "watch_queue.db")
        return config.WATCH_QUEUE_DB

    def _queue_status(self):
        """وضعیت صف برای کارت پایش/تست‌ها؛ فقط وقتی روش جدید تا حالا شروع شده."""
        if self._queue_db is None:
            return None
        policy = watch_recovery(self._main.history)
        if self._worker is not None:
            return self._worker.status_dict()
        try:
            counts = watch_job_queue.WatchJobQueue(self._queue_db).counts()
        except Exception as exc:
            return {"error": str(exc), "owner": False,
                    "owner_error": "صف در دسترس نیست", "policy": policy}
        return {"pending": counts["pending"], "running": counts["running"],
                "uncertain": counts["uncertain"], "done": counts["done"],
                "failed": counts["failed"], "owner": False,
                "owner_error": "کارگر صف فعال نیست", "policy": policy,
                "last_recovery": None}

    def stop(self):
        # ۱.۶۶.۱۴۲: نگهبانِ پایش خاموش می‌شود (قبل از بقیه، تا ری‌استارت نکند)
        self._guard_stop.set()
        guard, self._guard_thread = self._guard_thread, None
        if guard is not None and guard.is_alive():
            guard.join(timeout=0.2)
        # ۱.۶۶.۸۳: زمان‌بندِ «فایل ناقص» خاموش می‌شود (تردِ daemon؛ بدون معطلی)
        self._retry_stop.set()
        self._retry_event.set()
        with self._retry_lock:
            self._retry_items = []
            thread, self._retry_thread = self._retry_thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.2)
        current, self._watcher = self._watcher, None
        self._watching = False
        if current is not None:
            try:
                current.stop()
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        # ۱.۶۶.۳۶ (مورد۱): کارگر صف هم تمیز متوقف می‌شود؛ کارهای pending
        # در دیتابیس می‌مانند و اجرای بعدی (خودکار/دستی) بهشان می‌رسد.
        worker, self._worker = self._worker, None
        self._queue = None
        if worker is not None:
            try:
                worker.stop()
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        self._message = "پایش خودکار متوقف است."
        if self._queue_db is not None:
            self._message += " — کارهای باقی‌مانده در صف برای اجرای بعدی می‌مانند"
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
        """رویداد آماده‌شدن فایل — بر اساس روشِ فعالِ همین اجرا.

        روش فعلی: همان پردازش و چاپِ همان لحظه (بدون تغییر رفتار).
        روش جدید: فقط ثبت سریع در صف؛ پردازش/چاپ با کارگر جداگانه انجام می‌شود
        تا ترد پایش هرگز چند ثانیه پشتِ چاپ معطل نماند.
        """
        if self._method == METHOD_INLINE or self._method is None:
            result, parsed = self._process_path(path)
            self._push(result, parsed, path)
            if result == app_core.RESULT_INCOMPLETE:
                self._schedule_incomplete_retry(path)
            return
        # ---- روش جدید: enqueue سریع (امضا = تغییر سنج، نه ذخیرهٔ محتوا) ----
        sig = watch_queue_worker.signature_of(path)
        if not sig:
            self._push(app_core.RESULT_ERROR, {
                "filename": os.path.basename(str(path)),
                "error": "فایل قبل از ثبت در صف ناپدید شد"}, path)
            return
        if self._queue is None:
            # صف ساخته نشده (خطای دیتابیس) ← پردازش مستقیم تا گزارش گم نشود
            result, parsed = self._process_path(path)
            self._push(result, parsed, path)
            return
        try:
            fresh = self._queue.enqueue(self._main.folder or "", path, sig)
        except Exception:
            logger.debug("enqueue failed — inline fallback", exc_info=True)
            result, parsed = self._process_path(path)
            self._push(result, parsed, path)
            return
        if fresh:
            # کارِ تازه ثبت شد؛ امضای یکسان از قبل در صف/انجام‌شده است ← تکرار رویداد
            if self._worker is not None:
                self._worker.wake()
        return

    def _worker_process(self, path):
        """کال‌بک کارگر صف: پردازش + رویداد رابط، و برگرداندن حالت برای finish."""
        result, parsed = self._process_path(path)
        event = self._push(result, parsed, path) or {}
        if result == app_core.RESULT_INCOMPLETE:
            self._schedule_incomplete_retry(path)
        done = (app_core.RESULT_PRINTED, app_core.RESULT_WITNESS,
                app_core.RESULT_DUPLICATE, app_core.RESULT_SKIPPED_EMPTY,
                app_core.RESULT_INCOMPLETE)
        state = "done" if result in done else "failed"
        return state, event.get("message", "")

    def _process_path(self, path, dup_auth=None, allow_incomplete=False):
        """همان پردازش/چاپِ قبلی — بدون push؛ هم مسیر فعلی و هم کارگر صف از این است.

        ``dup_auth`` فقط از مسیرِ «تأیید چاپ تکراری» (رمز + دلیل) می‌آید و
        دروازهٔ ضدتکرار را برای همین یک بار باز می‌کند؛ بدون آن رفتار قبلی است.
        """
        main = self._main
        printer = (main.printer or "").strip()
        templates = main._templates()
        fonts = main._fonts()
        styles = main._styles()          # ۱.۴۵.۰: سبک متن هر کادر
        offsets = main._offsets()
        username, code, parts = self._user_context()
        try:
            with self._print_lock:
                # ۱.۶۶.۱۴۲: «چاپ در جریان است» از همین لحظه ثبت می‌شود تا اگر
                # درایور/اسپولر گیر کند، رابط بگوید «در حال چاپ… N ثانیه» نه «هنگ».
                self._print_started = time.monotonic()
                self._print_job = os.path.basename(str(path))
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
                    dup_auth=dup_auth,
                    allow_incomplete=allow_incomplete,
                    **main._paper_kwargs(printer))
        except Exception as exc:      # هیچ خطایی نباید ترد پایش را بخواباند
            result, parsed = app_core.RESULT_ERROR, {
                "filename": os.path.basename(str(path)), "error": str(exc)}
        finally:
            # ۱.۶۶.۱۴۲: پرچمِ چاپ پاک می‌شود و آمار تازه می‌شود
            self._print_started = None
            self._print_job = ""
            self._stats_cache = (0.0, None)
        return result, parsed or {}

    # ---- ۱.۶۶.۸۳: گزارش ناقص — یک زمان‌بندِ واحد برای همهٔ انتظارها ----
    MAX_PENDING_INCOMPLETE = 200   # سقفِ انتظارهای هم‌زمان (حافظه هرگز بی‌پایان رشد نمی‌کند)

    def _schedule_incomplete_retry(self, path, wait=None):
        """اگر فایل ناقص به نظر رسید و دیگر تغییر نکرد، یک‌بار دیگر (با اجازهٔ چاپ).

        یک فهرستِ کوچک + یک تردِ daemon: همان مسیر دوباره زمان‌بندی شود، فقط یک
        مورد می‌ماند؛ و فهرست از ``MAX_PENDING_INCOMPLETE`` بیشتر نمی‌شود.
        """
        sig = watch_queue_worker.signature_of(path)
        if not sig:
            return
        if wait is None:
            wait = float(getattr(config, "WATCH_INCOMPLETE_WAIT_SEC", 10.0) or 10.0)
        due = time.monotonic() + max(0.0, float(wait))
        with self._retry_lock:
            items = [item for item in self._retry_items if item[1] != path]
            items.append((due, path, sig))
            items.sort(key=lambda item: item[0])
            if len(items) > self.MAX_PENDING_INCOMPLETE:
                items = items[-self.MAX_PENDING_INCOMPLETE:]
            self._retry_items = items
            start_thread = self._retry_thread is None or not self._retry_thread.is_alive()
        self._retry_event.set()
        if start_thread:
            self._start_retry_thread()

    def _start_retry_thread(self):
        with self._retry_lock:
            if self._retry_thread is not None and self._retry_thread.is_alive():
                return
            self._retry_stop.clear()
            self._retry_thread = threading.Thread(target=self._retry_loop,
                                                  name="ict-incomplete-retry",
                                                  daemon=True)
            thread = self._retry_thread
        thread.start()

    def _retry_loop(self):
        """تردِ واحد: هر مورد در وقتش پردازش می‌شود؛ با stop() تمام می‌شود."""
        while not self._retry_stop.is_set():
            item, wait = None, 1.0
            now = time.monotonic()
            with self._retry_lock:
                if self._retry_items and self._retry_items[0][0] <= now:
                    item = self._retry_items.pop(0)
                elif self._retry_items:
                    wait = min(1.0, max(0.01, self._retry_items[0][0] - now))
            if item is not None:
                self._retry_incomplete(item[1], item[2])
                continue
            self._retry_event.wait(wait)
            self._retry_event.clear()

    def pending_retries(self):
        """تعداد انتظارهای فعلی (برای تست/نمایش وضعیت)."""
        with self._retry_lock:
            return len(self._retry_items)

    def _retry_incomplete(self, path, sig):
        """فایل همان‌جور مانده (کامل نشد) ⇒ برای اینکه بی‌چاپ نماند، همین‌جا چاپ شود.

        اگر فایل تغییر کرده باشد، رویداد تازهٔ پایش خودش می‌آید و این تایمر کاری نمی‌کند.
        """
        try:
            if not os.path.exists(path):
                return
            if watch_queue_worker.signature_of(path) != sig:
                return
            result, parsed = self._process_path(path, allow_incomplete=True)
            self._push(result, parsed, path)
        except Exception:
            logger.debug("incomplete retry failed", exc_info=True)

    def process_duplicate(self, path, dup_info):
        """چاپِ تکراریِ «تأییدشده» — همان پردازش با باز بودنِ دروازهٔ ضدتکرار.

        ``dup_info`` خروجیِ موفقِ ``dup_auth.authorize`` است (رمز قبلاً تأیید شده).
        خروجی: (result, parsed, event) مثل همان رویدادِ عادیِ رابط.

        قفلِ چاپ داخلِ خودِ ``_process_path`` گرفته می‌شود — اینجا دوباره
        نمی‌گیریم (قفل غیربازگشتی است و گرفتنِ دوم قفلِ مرگ است).
        """
        result, parsed = self._process_path(path, dup_auth=dup_info)
        event = self._push(result, parsed, path) or {}
        if result == app_core.RESULT_PRINTED and event:
            # ۱.۶۶.۴۱: رویدادِ زنده هم باید بگوید این چاپ «با تأیید سرپرست» بوده
            fname = event.get("filename") or os.path.basename(str(path))
            event["message"] = f"چاپ شد — با تأیید سرپرست: {fname}"
        return result, parsed, event

    def _push(self, result, parsed, path=""):
        filename = parsed.get("filename") or os.path.basename(str(path))
        # ۱.۶۶.۱۴۳: فاصلهٔ «آخرین نوشتنِ فایل» تا «پردازش» — عددی که نشان می‌دهد
        # پایش تنبل نیست. در حالت عادی چند صد میلی‌ثانیه است.
        try:
            self._last_latency_ms = max(0.0, (time.time() - os.path.getmtime(str(path))) * 1000.0)
        except (OSError, TypeError, ValueError):
            pass
        if result == app_core.RESULT_WITNESS:
            # ۱.۴۴.۰: «این برد نمونهٔ شاهد است» — از بارکد روی برد شناخته شد
            witness_code = parsed.get("witness_code", "")
            message, ok = f"برگهٔ شاهد «{witness_code}» چاپ شد: {filename}", True
        elif result == app_core.RESULT_PRINTED:
            message, ok = f"چاپ شد: {filename}", True
        elif result == app_core.RESULT_DUPLICATE:
            message, ok = f"تکراری — چاپ نشد: {filename}", None
        elif result == app_core.RESULT_FAILED:
            # ۱.۶۶.۷۸: دلیلِ فارسیِ گویا (پرینتر خاموش/کاغذ تمام/درایور…) — نه متن خام ویندوز
            detail = parsed.get("print_reason") or ""
            if not detail:
                detail = print_reasons.explain(parsed.get("print_error") or
                                               (parsed.get("detail") if parsed.get("witness_code") else ""))
            message = f"چاپ ناموفق: {filename} — {detail}"
            if int(parsed.get("print_completed", 0) or 0) == 0:
                message += " — با رسیدن فایل بعدی دوباره چاپ می‌شود"
            ok = False
        elif result == app_core.RESULT_MISSING_FIELD:
            # ۱.۶۶.۸۲: شرط تیک‌خورده در گزارش خالی است — لیبل چاپ نشد و دلیلش روشن است
            reason = parsed.get("print_reason") or ""
            message = f"چاپ نشد — {reason or 'شرط ضدتکرار در گزارش خالی است'}: {filename}"
            ok = False
        elif result == app_core.RESULT_INCOMPLETE:
            # ۱.۶۶.۸۳: گزارش هنوز کامل نوشته نشده — هیچ لیبلی چاپ نشد
            reason = parsed.get("print_reason") or ""
            message = f"چاپ نشد — {reason or 'فایل گزارش ناقص است'}: {filename}"
            ok = False
        elif result == app_core.RESULT_SKIPPED_EMPTY:
            if str(parsed.get("status") or "").strip().upper() == "FAIL":
                message = f"FAIL — متن خالی؛ رویداد ثبت شد و چیزی چاپ نشد: {filename}"
            else:
                message = f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}"
            ok = None
        else:
            message, ok = f"فایل خوانا نبود: {filename}", False
        with self._events_lock:
            self._seq += 1
            status = parsed.get("status", "") or ""
            info = result_labels.history_item(result, status)
            printed = result in (app_core.RESULT_PRINTED, app_core.RESULT_WITNESS)
            event = {
                "id": self._seq,
                "print_status": "printed" if printed else "not_printed",
                "print_reason": "" if printed else str(
                    parsed.get("print_reason") or parsed.get("print_error") or ""),
                # پیام ۱۰ ثانیه‌ای وسط صفحه: چاپ‌نشدن (با دلیل) و لیبل تکراری
                "show_note": result in (app_core.RESULT_FAILED, app_core.RESULT_DUPLICATE,
                                        app_core.RESULT_MISSING_FIELD,
                                        app_core.RESULT_INCOMPLETE),
                "result": result,
                "result_label": info["label"] or result,
                "result_hint": info["hint"],
                "result_tone": info["tone"],
                "filename": filename,
                "status": status,
                "serial": parsed.get("serial", "") or "",
                "unique_id": parsed.get("unique_id", "") or "",
                "witness_code": parsed.get("witness_code", "") or "",
                "message": message,
                "ok": ok,
                "at_text": jalali.now_text(),
            }
            if result == app_core.RESULT_DUPLICATE:
                # درخواست صاحب پروژه: رابط باید پنجرهٔ «تأیید چاپ تکراری»
                # (رمزِ تأییدکننده + دلیل) را با همین رویداد باز کند.
                event["needs_auth"] = True
                event["path"] = str(path or "")
                # رویدادِ زنده هنوز تصمیمی نگرفته — پیام نباید بگوید «چاپ نشد»؛
                # برچسبِ ذخیره‌شده در تاریخچه دست‌نخورده می‌ماند («تکراری — چاپ نشد»).
                event["result_label"] = "تکراری — در انتظار تأیید"
                event["message"] = f"تکراری — در انتظار تأیید: {filename}"
            self._events.append(event)
            if len(self._events) > MAX_EVENTS:
                del self._events[:-MAX_EVENTS]
            # ۱.۶۶.۱۴۲: رویداد تازه ← آمار و صف باید از نو خوانده شوند
            self._stats_cache = (0.0, None)
            self._queue_cache = (0.0, None)
            return event
