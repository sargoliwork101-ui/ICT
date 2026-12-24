# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تاریخچهٔ چاپ و تنظیمات (SQLite محلی — نگهداری تا ابد)
# Version: 1.48.0
# -------------------------------------------------------------------

from contextlib import contextmanager
import csv
import hashlib
import json
import os
import sqlite3
from datetime import date, datetime, timedelta

import db

# ۱.۴۷.۰ (درخواست صاحب پروژه): «این تعداد روزبه‌روز از صفر شروع بشه و در
# تنظیمات قابل تنظیم باشه (۷ روزه، یک ماهه…) — دیفالتش ۱ روز.»
PERIOD_KEY = "stats_period_days"
DEFAULT_PERIOD = 1
# (روز, برچسب فارسی) — ۰ یعنی «همهٔ تاریخچه» (بی‌نهایت)
PERIOD_CHOICES = (
    (1, "۱ روز — از نیمه‌شب امروز"),
    (7, "۷ روز اخیر"),
    (30, "۳۰ روز اخیر (یک ماه)"),
    (0, "همهٔ تاریخچه (بدون صفر شدن)"),
)
PERIOD_VALUES = tuple(value for value, _label in PERIOD_CHOICES)


def normalize_period(value):
    """هر ورودی → یکی از مقدارهای مجاز؛ نامعتبر = پیش‌فرض (۱ روز)."""
    try:
        number = int(str(value).strip() or DEFAULT_PERIOD)
    except (TypeError, ValueError):
        return DEFAULT_PERIOD
    return number if number in PERIOD_VALUES else DEFAULT_PERIOD


def period_label(value):
    days = normalize_period(value)
    for number, label in PERIOD_CHOICES:
        if number == days:
            return label
    return PERIOD_CHOICES[0][1]


def period_since(value, now=None):
    """شروع بازه به‌صورت رشتهٔ ISO (همان قالب `created_at`) — ۰ = None (همه).

    قاعده: هر بازه از **نیمه‌شب** شروع می‌شود، پس با عوض شدن روز شمارنده واقعاً
    صفر می‌شود (نه «۲۴ ساعت شناور»).
    """
    days = normalize_period(value)
    if days == 0:
        return None
    today = (now or datetime.now()).date()
    start = today - timedelta(days=days - 1)
    return datetime.combine(start, datetime.min.time()).isoformat(timespec="seconds")


# ستون‌های نمایشیِ تاریخچه — عیناً همان‌هایی که کاربر می‌بیند/CSV می‌گیرد.
# ۱.۶۶.۱۱۲: جای «SELECT *» از این فهرست استفاده می‌شود تا ستونِ داخلیِ
# user_id (آدرسِ عددی) هرگز وارد خروجیِ رابط کاربری/پشتیبان نشود و خروجی‌ها
# مو‌به‌مو مثل قبل بمانند.
EVENT_COLUMNS = ("id", "unique_id", "filename", "status", "result", "printer", "detail",
                 "created_at", "user", "serial", "test_date", "test_time", "test_status",
                 "confirmer", "approval_reason", "print_error", "printed")

EVENT_SELECT = ", ".join(EVENT_COLUMNS)


def _at_day_boundary(moment):
    """آیا این زمان دقیقاً آغاز یک روز است؟ (شرطِ استفاده از «جمع روزانه»)"""
    text = str(moment or "").strip()
    if not text:
        return True
    # قالب‌های ISO: «YYYY-MM-DDTHH:MM:SS» یا «YYYY-MM-DD HH:MM:SS»
    if len(text) < 19:
        return False
    return text[11:19] == "00:00:00"


def _clean_user(user):
    """نام کاربری برای ستون `user` (خالی هم مجاز است: رویدادهای سیستم/بی‌کاربر)."""
    return str(user or "").strip()


def _csv_cell(value):
    """جلوگیری از تزریق فرمول در خروجی CSV (Excel/Calc)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return value


@contextmanager
def _connect(db_path):
    # ۱.۶۶.۵۵: از دروازهٔ واحد — محلی SQLite یا سرور در حالت سرور
    conn = db.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    # ۱.۵۴.۰: بهینه‌سازی سرعت خواندن/نوشتن هم‌زمان و جلوگیری از کند شدن با رشد دیتابیس
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-8000")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fail_run_text(row):
    """زمانِ دورِ یک ردیف لاگ خطا برای نمایش: تاریخ میلادی فایل → شمسی."""
    date = str((row or {}).get("run_date") or "").strip()
    time_ = str((row or {}).get("run_time") or "").strip()
    try:
        moment = datetime.strptime(f"{date} {time_}".strip(),
                                   "%m/%d/%y %H:%M:%S")
    except ValueError:
        return f"{date} {time_}".strip()
    import jalali
    return jalali.format_datetime(moment)


class PrintHistory:
    """تاریخچهٔ چاپ؛ هر «چاپ موفق» فقط یک‌بار per شناسه ثبت می‌شود (قانون ضدچاپ تکراری)."""

    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with _connect(db_path) as conn:
            # ۱.۶۶.۱۱۳: جدولِ کلیدهای ضدتکرار «بدون ردیف» ساخته می‌شود
            # (WITHOUT ROWID). کلیدِ این جدول متن است، پس در حالتِ عادی داده دو
            # بار ذخیره می‌شد: یک‌بار در جدول و یک‌بار در ایندکسِ خودکارِ کلید.
            # در جدولِ بدون‌ردیف، خودِ کلید ساختارِ داده است → همان ردیف‌ها،
            # همان ستون‌ها، **هیچ داده‌ای حذف نمی‌شود**، فقط جای کمتری می‌گیرد.
            # (در حالت سرور MySQL، «WITHOUT ROWID» معنا ندارد → فقط محلی ساخته می‌شود)
            packed = " WITHOUT ROWID" if isinstance(conn, sqlite3.Connection) else ""
            conn.execute("""CREATE TABLE IF NOT EXISTS printed_ids(
                unique_id TEXT PRIMARY KEY,
                printed_at TEXT NOT NULL,
                printer TEXT,
                status TEXT,
                filename TEXT)%s""" % packed)
            conn.execute("""CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unique_id TEXT,
                filename TEXT,
                status TEXT,
                result TEXT NOT NULL,   -- printed | duplicate | failed | error
                printer TEXT,
                detail TEXT,
                created_at TEXT NOT NULL,
                user_id INTEGER)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS kv(
                key TEXT PRIMARY KEY,
                value TEXT)""")
            # ۱.۶۶.۱۱۴: «جمع روزانه» — جدولِ مشتق (نه منبعِ داده). هدفش فقط سرعتِ
            # کادر آمار و پروندهٔ کاربر است: امروز برای شمردنِ کارِ یک کاربر، SQLite
            # باید همهٔ رویدادهای او را بخواند (اندازه‌گیری: ۸۴۲ میلی‌ثانیه روی ۲۰۰
            # هزار رویداد). با این جدول، جواب از چند ده ردیف خوانده می‌شود.
            # کلید (روز، نامِ کوچک‌شده، نتیجه، وضعیت) و «total» تعداد.
            packed_daily = " WITHOUT ROWID" if isinstance(conn, sqlite3.Connection) else ""
            conn.execute("""CREATE TABLE IF NOT EXISTS stats_daily(
                day TEXT NOT NULL,
                username TEXT NOT NULL DEFAULT '',
                result TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                printer TEXT NOT NULL DEFAULT '',
                total INTEGER NOT NULL DEFAULT 0,
                user_id INTEGER,
                PRIMARY KEY(day, username, result, status, printer))%s""" % packed_daily)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_stats_daily_user "
                         "ON stats_daily(username, day)")
            # وضعیتِ داخلیِ همین کش (آماده؟ تا کدام شناسه؟) در جدولِ جدا نگه داشته
            # می‌شود، نه در `kv`؛ چون `kv` «تنظیم‌های کاربر» است و شمارشش در
            # پشتیبان و رابط کاربری دیده می‌شود و نباید عوض شود.
            conn.execute("""CREATE TABLE IF NOT EXISTS stats_meta(
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL)%s""" % packed_daily)
            # ۱.۴۷.۰: «هر کاربر چند تست گرفته؟» — نام کاربریِ همان نشست روی هر
            # رویداد ثبت می‌شود تا پروندهٔ کاربر از تاریخچه ساخته شود.
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(events)")}
            if "user" not in columns:
                conn.execute("ALTER TABLE events ADD COLUMN user TEXT NOT NULL DEFAULT ''")
            if "serial" not in columns:
                conn.execute("ALTER TABLE events ADD COLUMN serial TEXT NOT NULL DEFAULT ''")
            # ۱.۶۶.۱۱۲: آدرسِ عددیِ کاربر روی هر رویداد (کلیدِ وصل به users.id).
            # ستونِ متنیِ «user» می‌ماند و همان چیزی است که نمایش می‌شود؛
            # این ستون فقط پیوندِ داخلی/یکپارچگی است و هرگز به خروجی نمی‌رود.
            if "user_id" not in columns:
                conn.execute("ALTER TABLE events ADD COLUMN user_id INTEGER")
            for column in ("test_date", "test_time", "test_status", "confirmer", "approval_reason",
                           "print_error"):
                if column not in columns:
                    conn.execute(f"ALTER TABLE events ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
            # ۱.۶۶.۷۸: ستون «وضعیت چاپ» — ۱ = لیبل واقعاً چاپ شد، ۰ = چاپ نشد (دلیلش در print_error)
            if "printed" not in columns:
                conn.execute("ALTER TABLE events ADD COLUMN printed INTEGER NOT NULL DEFAULT 0")
                # رکوردهای قدیمی به‌صورت محافظه‌کارانه: فقط چاپ‌های موفقِ ثبت‌شده علامت می‌خورند
                conn.execute("UPDATE events SET printed=1 WHERE result IN ('printed','witness')")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_serial ON events(serial, id DESC)")
            # ۱.۶۶.۱۱۴: ایندکسِ قدیمیِ (user, created_at) هیچ کوئری‌ای را سرو
            # نمی‌کرد (همهٔ کوئری‌ها `LOWER(user)` می‌نویسند) و فقط هزینهٔ نوشتن
            # داشت؛ جایش ایندکسِ «تازه‌ترین رویدادهای یک کاربر» آمد که همان
            # ۵۰۰ ردیفِ آخرِ پرونده را بدون مرتب‌سازیِ موقت می‌دهد
            # (اندازه‌گیری: ۱۰۰ → چند میلی‌ثانیه).
            try:
                conn.execute("DROP INDEX IF EXISTS idx_events_user")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_recent "
                             "ON events(LOWER(user), id DESC)")
            except Exception:
                pass      # حالت سرور — بی‌ایندکس هم درست کار می‌کند
            # ۱.۶۶.۱۱۰ (بهینه‌سازی بی‌تغییر): کوئری‌ها با LOWER(user)=LOWER(?) نوشته
            # شده‌اند و SQLite برای مقایسهٔ تابعی از ایندکسِ سادهٔ بالا استفاده نمی‌کند.
            # ایندکسِ «عبارتی» روی همان LOWER(user) بدون عوض‌کردن یک خط کوئری،
            # نتایج را عیناً همان نگه می‌دارد و اسکن کامل را به جستجوی ایندکسی
            # تبدیل می‌کند (اندازه‌گیری: ۲۸ms → ۸.۹ms روی ۲۰۰ هزار ردیف).
            try:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_lower "
                             "ON events(LOWER(user), created_at)")
            except Exception:
                pass      # حالت سرور (MySQL) ایندکسِ عبارتی ندارد؛ بی‌ایندکس هم کار می‌کند
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_created_at "
                         "ON events(created_at DESC)")
            # ۱.۶۶.۱۱۴: «چند لیبلِ یکتا» در پروندهٔ کاربر. بدون ایندکس، SQLite برای
            # COUNT(DISTINCT unique_id) یک درختِ موقت می‌سازد (اندازه‌گیری: ۲۶۷
            # میلی‌ثانیه روی ۲۰۰ هزار ردیف)؛ با این ایندکس همان کار ۳۸ میلی‌ثانیه
            # می‌شود (۲۱ بایت برای هر ردیف).
            try:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_uid "
                             "ON events(LOWER(user), unique_id)")
            except Exception:
                pass      # حالت سرور — بی‌ایندکس هم درست کار می‌کند
            # ایندکسِ ستونِ فرزند (قاعدهٔ کلیدِ خارجی): پیوندِ کاربر و حذفِ کاربر
            # نباید اسکنِ کامل شود.
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_id "
                         "ON events(user_id)")
            # ۱.۶۶.۱۱۱: شکستنِ جدول سنگین خطاها به دو جدولِ مرتبط با شناسه
            # (اصول SQL): «سربرگِ هر دور» یک ردیف در fail_runs و «هر خط» یک ردیف
            # در fail_report_lines با run_id. اطلاعات یکسان است، تکرارِ سربرگ در هر خط
            # حذف می‌شود (اندازه‌گیری: ۳۱۴ → ۱۰۸ بایت برای هر خط).
            # نام جدول خط‌ها «fail_report_lines» است نه «fail_lines»، چون در
            # دیتابیس‌های خیلی قدیمی جدولی با همان نام fail_lines وجود دارد و
            # نباید با آن قاطی شود (دادهٔ آن دست‌نخورده می‌ماند).
            # جدول قدیمی fail_run_lines فقط در دیتابیس‌های قدیمی وجود دارد و
            # پس از مهاجرتِ بررسی‌شده به fail_run_lines_old تغییر نام می‌دهد.
            conn.execute("""CREATE TABLE IF NOT EXISTS fail_runs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_key CHAR(64) NOT NULL UNIQUE,
                source_folder TEXT NOT NULL DEFAULT '',
                report_name TEXT NOT NULL DEFAULT '',
                serial VARCHAR(191) NOT NULL DEFAULT '',
                run_date TEXT NOT NULL DEFAULT '',
                run_time TEXT NOT NULL DEFAULT '',
                line_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS fail_report_lines(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                line_no INTEGER NOT NULL,
                step TEXT, board TEXT, type TEXT, device TEXT, ideal TEXT,
                ch_p TEXT, ch_n TEXT, lc TEXT, std TEXT,
                t_p TEXT, t_n TEXT, meas TEXT, error_pct TEXT, result TEXT,
                UNIQUE(run_id, line_no))""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_fail_report_lines_run "
                         "ON fail_report_lines(run_id, line_no)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_fail_runs_serial "
                         "ON fail_runs(serial, id)")
            # ایندکسِ جدولِ قدیمی فقط برای دیتابیس‌هایی که هنوز آن جدول را دارند
            # (ساخت ایندکس روی جدولِ ناموجود خطا می‌دهد، پس وجودش را می‌پرسیم).
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='fail_run_lines'").fetchone():
                conn.execute("CREATE INDEX IF NOT EXISTS idx_fail_run_lines_serial "
                             "ON fail_run_lines(serial, id)")
            # ۱.۶۶.۱۱۲ (ایندکسِ پوشا — صفر ریسک): کادر «آمار» دو ستون
            # result/status را گروه‌بندی می‌کند؛ بدون ایندکسِ مناسب، SQLite کلِ
            # جدول را روی ردیف‌های پهن اسکن می‌کند. ایندکسِ زیر همهٔ ستون‌های لازمِ
            # آن کوئری را دارد، پس اسکن روی برگه‌های باریکِ ایندکس انجام می‌شود
            # («SCAN events USING COVERING INDEX») و جدول خوانده نمی‌شود.
            # اندازه‌گیری روی ۲۰۰ هزار رویداد با همین کد:
            #   stats() بی‌بازهٔ زمانی: ۲۹۴٫۷ → ۱۷٫۷ میلی‌ثانیه (۱۶٫۶ برابر)
            #   stats(days=30):          ۴۴٫۹ → ۱۳٫۰ میلی‌ثانیه (۳٫۵ برابر)
            # این ایندکس جایگزینِ idx_events_result_created (result, created_at)
            # می‌شود، نه اضافه‌بر آن: هیچ کوئری‌ای در برنامه با نتیجهٔ مشخص
            # «به‌ترتیبِ زمانِ نزولی» نمی‌خواند، پس یک ایندکسِ پهن‌تر کافی است و
            # تعداد ایندکس‌ها (و هزینهٔ نوشتن) زیاد نمی‌شود.
            try:
                conn.execute("DROP INDEX IF EXISTS idx_events_result_created")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_events_result_all "
                             "ON events(result, status, created_at)")
            except Exception:
                pass      # حالت سرور یا دیتابیسِ فقط‌خواندنی — بی‌ایندکس هم درست کار می‌کند
        # ۱.۶۶.۱۱۳: تبدیلِ امنِ جدولِ کلیدها به «بدون ردیف» (نصف فضا، همان داده).
        # هر خطایی فقط گزارش می‌شود؛ بالا آمدنِ برنامه نباید بشکند.
        try:
            self.packed_keys = self._pack_printed_ids()
        except Exception as exc:            # pragma: no cover - محافظ
            self.packed_keys = {"status": "error", "message": str(exc)}
        self._migrate_condition_keys()
        # ۱.۶۶.۱۱۱: مهاجرتِ بررسی‌شدهٔ جدول سنگین خطاها (سربرگ + خط).
        # هر خطایی این‌جا فقط ثبت می‌شود؛ بالا آمدنِ برنامه نباید بشکند.
        try:
            self.split_report = self._split_fail_lines()
        except Exception as exc:            # pragma: no cover - محافظ
            self.split_report = {"status": "error", "message": str(exc)}
        # ۱.۶۶.۱۱۴: هم‌گام‌سازیِ «جمع روزانه» با تاریخچه (دسته‌ای، قابل‌ادامه،
        # با نشانگرِ شناسه). اگر کامل نشود، خواندن‌ها **به تاریخچهٔ خام** برمی‌گردند
        # تا هیچ‌وقت عددِ نادرست نشان داده نشود.
        try:
            self.daily_report = self._refresh_stats_daily()
        except Exception as exc:            # pragma: no cover - محافظ
            self.daily_report = {"status": "error", "message": str(exc)}
        # ۱.۶۶.۱۱۲: پیوندِ عددیِ کاربر روی تاریخچه/لاگ (دسته‌ای و قابل‌ادامه؛ فقط
        # ردیف‌های تازه بررسی می‌شوند). هر خطایی فقط گزارش می‌شود.
        try:
            import auth as _auth        # وارد کردنِ تنبل: storage نباید به auth وابسته باشد
            self.user_links = _auth.relink_user_ids(self.db_path)
        except Exception as exc:            # pragma: no cover - محافظ
            self.user_links = {"status": "error", "message": str(exc)}

    def _migrate_condition_keys(self):
        """مهاجرتِ یک‌باره (۱.۶۶.۳۹): شناسه‌های قدیمیِ ترکیبی → کلیدهای شرط.

        درخواست صاحب پروژه: «این‌ها باید توی دیتابیس بمونه و هیچوقت چاپ نشه
        اگر این شرط‌ها تکرار شد» — پس رکوردهای قدیمی هم باید به شرطِ مستقل
        تبدیل شوند تا کپیِ همان فایلِ قدیمی هم گیر بیفتد. فقط یک‌بار اجرا
        می‌شود (پرچم در kv)؛ شکستِ مهاجرت نباید راه‌اندازی را بشکند.
        """
        try:
            if self.get_kv("cond_keys_migrated"):
                return
            import dedup as dedup_rules
            with _connect(self.db_path) as conn:
                rows = conn.execute(
                    "SELECT unique_id, printed_at, printer, status, filename "
                    "FROM printed_ids WHERE unique_id NOT LIKE ?",
                    (dedup_rules.KEY_PREFIX + "%",)).fetchall()
                for row in rows:
                    for key in dedup_rules.keys_from_old_uid(row["unique_id"]):
                        conn.execute(
                            "INSERT OR IGNORE INTO printed_ids"
                            "(unique_id, printed_at, printer, status, filename) "
                            "VALUES(?, ?, ?, ?, ?)",
                            (key, row["printed_at"], row["printer"] or "",
                             row["status"] or "", row["filename"] or ""))
            # پرچم فقط وقتی ثبت می‌شود که واقعاً رکوردِ قدیمی‌ای مهاجرت کرده باشد —
            # دیتابیسِ تازه پرچم نمی‌گیرد (پاک‌بودن kv برای پشتیبان/تست‌ها).
            if rows:
                self.set_kv("cond_keys_migrated", "1")
        except Exception:
            pass  # مهاجرت نباید ساختِ تاریخچه را متوقف کند

    # ---- تنظیمات کاربر (کلید/مقدار) ----
    def get_kv(self, key, default=""):
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_kv(self, key, value):
        with _connect(self.db_path) as conn:
            conn.execute("INSERT INTO kv(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, str(value)))

    # ---- ضدچاپ تکراری ----
    def is_printed(self, unique_id):
        if not unique_id:
            return False
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT 1 FROM printed_ids WHERE unique_id=?",
                               (unique_id,)).fetchone()
        return row is not None

    def record_printed(self, unique_id, filename, status, printer, user="", keys=(),
                       detail="", serial="", test_date="", test_time="", test_status="",
                       confirmer="", approval_reason=""):
        """ثبتِ چاپِ موفق: شناسهٔ ترکیبی + کلیدهای شرطِ مستقل (هر کدام یک‌بار).

        ``detail`` در ستون «توضیح»ِ تاریخچه می‌نشیند (مثلاً «با تأیید سرپرست …»).
        """
        now = datetime.now().isoformat(timespec="seconds")
        with _connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO printed_ids(unique_id, printed_at, printer, status, filename) "
                         "VALUES(?, ?, ?, ?, ?)",
                         (unique_id, now, printer, status, filename))
            for key in keys or ():
                if key and key != unique_id:
                    conn.execute("INSERT OR IGNORE INTO printed_ids"
                                 "(unique_id, printed_at, printer, status, filename) "
                                 "VALUES(?, ?, ?, ?, ?)",
                                 (key, now, printer, status, filename))
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, detail, "
                         "created_at, user, serial, test_date, test_time, test_status, confirmer, "
                         "approval_reason, printed, print_error, user_id) "
                         "VALUES(?, ?, ?, 'printed', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, '', ?)",
                         (unique_id, filename, status, printer, str(detail or ""), now,
                          _clean_user(user), str(serial or "").strip(), str(test_date or ""),
                          str(test_time or ""), str(test_status or ""), str(confirmer or ""),
                          str(approval_reason or ""), db.user_id_for(conn, user)))
            # ۱.۶۶.۱۱۴: همان لحظه، جمع روزانه هم به‌روز می‌شود (یک ردیف کوچک) تا
            # کادر آمار/پروندهٔ کاربر مجبور نباشد کل تاریخچه را بخواند.
            self._bump_daily(conn, now, _clean_user(user), "printed", status,
                             printer=printer)

    def is_duplicate(self, unique_id, keys=()):
        """آیا این PASS تکراری است؟ — شناسهٔ ترکیبی **یا هر کدام از شرط‌ها**.

        (درخواست صاحب پروژه: «اگر یکیشون هم تکراری بود پرینت نده» — شرط‌ها
        مستقل‌اند و مقادیرشان تا ابد در همین جدول می‌ماند.)
        """
        if unique_id and self.is_printed(unique_id):
            return True
        for key in keys or ():
            if key and self.is_printed(key):
                return True
        return False

    def record_event(self, unique_id, filename, status, result, printer="", detail="", user="", serial="",
                     test_date="", test_time="", test_status="", confirmer="", approval_reason="",
                     printed=False, print_error=""):
        """ثبت رویداد. ``print_error`` دلیلِ فارسیِ چاپ‌نشدن است (۱.۶۶.۷۸)."""
        now = datetime.now().isoformat(timespec="seconds")
        with _connect(self.db_path) as conn:
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, detail, "
                         "created_at, user, serial, test_date, test_time, test_status, confirmer, "
                         "approval_reason, printed, print_error, user_id) "
                         "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (unique_id, filename, status, result, printer, str(detail), now,
                          _clean_user(user), str(serial or "").strip(), str(test_date or ""),
                          str(test_time or ""), str(test_status or ""), str(confirmer or ""),
                          str(approval_reason or ""), 1 if printed else 0, str(print_error or ""),
                          db.user_id_for(conn, user)))
            self._bump_daily(conn, now, _clean_user(user), result, status,
                             printer=printer)

    # ---- لاگ خطاها (۱.۶۶.۵۷) ----
    FAIL_COLUMNS = ("step", "board", "type", "device", "ideal", "ch_p",
                    "ch_n", "lc", "std", "t_p", "t_n", "meas", "error_pct",
                    "result")

    # ------------------------------------------------------------------
    # ۱.۶۶.۱۱۱ — مهاجرتِ جدولِ خطاها به دو جدولِ مرتبط (فقط اگر جدول قدیمی باشد)
    # ------------------------------------------------------------------
    SPLIT_FLAG = "fail_split_done"

    # ------------------------------------------------------------------
    # ۱.۶۶.۱۱۴ — جمع روزانه (stats_daily): کشِ مشتق برای سرعتِ آمار
    # ------------------------------------------------------------------
    DAILY_FLAG = "stats_daily_ready"
    DAILY_MARKER = "stats_daily_events_id"

    @staticmethod
    def _upsert_daily(conn, day, username, result, status, total, user_id=None, printer=""):
        """یک ردیفِ جمع روزانه را «اضافه» می‌کند (کلید یکتاست).

        ``printer`` هم بخشی از کلید است تا «پرتکرارترین پرینترهای یک کاربر» هم از
        همین جدولِ کوچک خوانده شود، نه با اسکنِ تاریخچه.
        """
        conn.execute(
            "INSERT INTO stats_daily(day, username, result, status, printer, total, user_id) "
            "VALUES(?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(day, username, result, status, printer) DO UPDATE SET "
            "total = total + excluded.total, "
            "user_id = COALESCE(excluded.user_id, stats_daily.user_id)",
            (day, username, result, status, str(printer or ""), int(total), user_id))

    def _daily_marker(self, conn):
        row = conn.execute("SELECT value FROM stats_meta WHERE key=?",
                           (self.DAILY_MARKER,)).fetchone()
        try:
            return int(str(row["value"]).strip() or 0) if row else 0
        except (TypeError, ValueError):
            return 0

    def _set_daily_marker(self, conn, value, ready):
        for key, text in ((self.DAILY_MARKER, str(int(value))),
                          (self.DAILY_FLAG, "1" if ready else "0")):
            conn.execute("INSERT INTO stats_meta(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, text))

    def _refresh_stats_daily(self, batch=20000, limit=400000):
        """هم‌گام‌کردنِ جمع روزانه با تاریخچه — دسته‌ای و قابل‌ادامه.

        قاعده‌ها:
        - هر دسته با **شناسهٔ رویداد** محدود می‌شود (`id > نشانگر AND id <= پایان`)
          و نشانگر در همان تراکنش جلو می‌رود؛ پس اجرای دوباره چیزی را دو بار
          نمی‌شمارد و بستنِ برنامه وسطِ کار چیزی را نصفه نمی‌گذارد.
        - تا وقتی به انتهای تاریخچه نرسیده، «آماده» علامت نمی‌خورد؛ خواندن‌ها هم
          در این حالت از تاریخچهٔ خام جواب می‌گیرند (عدد همیشه درست است).
        - سقفِ `limit` مانع می‌شود بالا آمدنِ برنامه روی دیتابیسِ خیلی بزرگ کند شود؛
          دفعهٔ بعد از همان‌جا ادامه می‌دهد.
        """
        report = {"status": "current", "rows": 0, "events": 0, "pending": 0}
        with _connect(self.db_path) as conn:
            top = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0] or 0)
            marker = self._daily_marker(conn)
            if marker > top:                  # مثلاً تاریخچه پاک شده است
                conn.execute("DELETE FROM stats_daily")
                marker = 0
            if marker == top:
                ready = conn.execute("SELECT value FROM stats_meta WHERE key=?",
                                     (self.DAILY_FLAG,)).fetchone()
                if not ready or str(ready["value"]).strip() != "1":
                    self._set_daily_marker(conn, top, True)
                report["status"] = "current"
                return report
            processed = 0
            start = marker
            while start < top and processed < limit:
                end = min(start + batch, top)
                rows = conn.execute(
                    "INSERT INTO stats_daily(day, username, result, status, printer, "
                    "total, user_id) "
                    "SELECT substr(created_at, 1, 10), LOWER(COALESCE(user, '')), "
                    "COALESCE(result, ''), COALESCE(status, ''), COALESCE(printer, ''), "
                    "COUNT(*), MAX(user_id) "
                    "FROM events WHERE id > ? AND id <= ? "
                    "GROUP BY 1, 2, 3, 4, 5 "
                    "ON CONFLICT(day, username, result, status, printer) DO UPDATE SET "
                    "total = total + excluded.total, "
                    "user_id = COALESCE(excluded.user_id, stats_daily.user_id)",
                    (start, end))
                report["rows"] += int(rows.rowcount or 0)
                report["events"] += end - start
                processed += end - start
                start = end
                self._set_daily_marker(conn, end, end >= top)
            report["status"] = "current" if start >= top else "partial"
            report["pending"] = max(0, top - start)
            if report["status"] == "current":
                self._set_daily_marker(conn, top, True)
        return report

    def _daily_is_ready(self):
        """آیا جمع روزانه دقیقاً به‌روز است؟ (اگر نه، خواندن از تاریخچهٔ خام)"""
        try:
            with _connect(self.db_path) as conn:
                row = conn.execute("SELECT value FROM stats_meta WHERE key=?",
                                   (self.DAILY_FLAG,)).fetchone()
                if not row or str(row["value"]).strip() != "1":
                    return False
                top = int(conn.execute(
                    "SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0] or 0)
                return self._daily_marker(conn) == top
        except Exception:
            return False

    def _bump_daily(self, conn, created_at, user, result, status, user_id=None, printer=""):
        """به‌روزرسانیِ جمع روزانه در همان تراکنشِ نوشتنِ رویداد."""
        try:
            self._upsert_daily(conn, str(created_at)[:10], str(user or "").strip().lower(),
                               str(result or ""), str(status or ""), 1, user_id, printer)
            # فقط نشانگر جلو می‌رود (پرچمِ «آماده» قبلاً ست شده و همان می‌ماند)؛
            # یک نوشتنِ کوچک کمتر روی مسیرِ داغِ چاپ.
            top = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0] or 0)
            conn.execute("INSERT INTO stats_meta(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (self.DAILY_MARKER, str(top)))
        except Exception:
            # اگر چیزی خطا داد، «آماده» را برمی‌داریم تا خواندن‌ها به تاریخچهٔ خام
            # برگردند (عددِ نادرست هرگز نمایش داده نمی‌شود) — نوشتنِ رویداد مهم‌تر است.
            try:
                conn.execute("INSERT INTO stats_meta(key, value) VALUES(?, '0') "
                             "ON CONFLICT(key) DO UPDATE SET value='0'", (self.DAILY_FLAG,))
            except Exception:
                pass

    PACK_COLUMNS = ("unique_id", "printed_at", "printer", "status", "filename")

    @staticmethod
    def _same_printed_keys(conn, old_table):
        """آیا **همهٔ** کلیدهای نسخهٔ قدیمی، با همان مقدارها، در جدول فعلی هستند؟

        نکتهٔ ریز (۱.۶۶.۱۱۳): بعد از تبدیل، مهاجرتِ کلیدهای شرط (`g:`…) کلیدهای
        **تازه‌ای** به همین جدول اضافه می‌کند؛ پس تعدادِ کل فعلی می‌تواند بیشتر از
        نسخهٔ قدیمی باشد. چیزی که باید تضمین شود این است که هیچ کلیدِ قدیمی گم
        نشده و مقدارش عوض نشده — نه اینکه تعداد برابر بماند.
        """
        try:
            bad = conn.execute(
                "SELECT COUNT(*) FROM %s o LEFT JOIN printed_ids n "
                "ON n.unique_id = o.unique_id WHERE n.unique_id IS NULL "
                "OR COALESCE(n.printed_at, '') <> COALESCE(o.printed_at, '') "
                "OR COALESCE(n.printer, '') <> COALESCE(o.printer, '') "
                "OR COALESCE(n.status, '') <> COALESCE(o.status, '') "
                "OR COALESCE(n.filename, '') <> COALESCE(o.filename, '')"
                % old_table).fetchone()[0]
            return int(bad or 0) == 0
        except Exception:
            return False

    def _pack_printed_ids(self):
        """printed_ids → همان جدول با ``WITHOUT ROWID`` (نصف فضا، صفر حذف).

        چرا: کلید اصلیِ این جدول متن است. در جدولِ معمولی، SQLite داده را در
        ساختارِ ردیف نگه می‌دارد و کلید را هم در یک ایندکسِ خودکار تکرار می‌کند —
        یعنی هر کلید **دو بار** روی دیسک است. در جدولِ «بدون ردیف» خودِ کلید
        ساختارِ داده است. حجم کمتر، جست‌وجوی کلید سریع‌تر، و رفتار برنامه
        (ضدچاپِ تکراری) کاملاً همان.

        مسیرِ امن (همان الگوی آزمودهٔ ۱.۶۶.۱۱۱):
        ۱) ساختِ ``printed_ids_new`` → کپی → بررسیِ تعداد و **همهٔ مقدارهای هر کلید**
        ۲) تغییر نام printed_ids → ``printed_ids_old`` و new → printed_ids
        ۳) در اجرای بعدی، دوباره مقایسه و فقط در صورت برابری آزادسازیِ فضا
        ۴) هر خطایی → برگشتِ کامل با SAVEPOINT (هیچ‌وقت جدول نیمه‌کاره)
        """
        report = {"status": "present", "keys": 0}
        with _connect(self.db_path) as conn:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if "printed_ids_old" in tables:
                if self._same_printed_keys(conn, "printed_ids_old"):
                    conn.execute("DROP TABLE printed_ids_old")
                    report["old"] = "dropped"
                else:
                    report["old"] = "kept"      # ناهمخوان → دست نمی‌زنیم
            row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' "
                               "AND name='printed_ids'").fetchone()
            sql_now = (row["sql"] or "") if row else ""
            if not sql_now:
                return report
            if "WITHOUT ROWID" in sql_now.upper():
                report["status"] = "packed"
                return report                    # از قبل تبدیل شده
            keys = int(conn.execute("SELECT COUNT(*) FROM printed_ids").fetchone()[0] or 0)
            conn.execute("SAVEPOINT pack_keys")
            try:
                if "printed_ids_new" in tables:
                    conn.execute("DROP TABLE printed_ids_new")     # باقی‌ماندهٔ اجرای نیمه‌کاره
                conn.execute("""CREATE TABLE printed_ids_new(
                    unique_id TEXT PRIMARY KEY,
                    printed_at TEXT NOT NULL,
                    printer TEXT,
                    status TEXT,
                    filename TEXT) WITHOUT ROWID""")
                conn.execute("INSERT OR IGNORE INTO printed_ids_new"
                             "(unique_id, printed_at, printer, status, filename) "
                             "SELECT unique_id, printed_at, printer, status, filename "
                             "FROM printed_ids")
                after = int(conn.execute(
                    "SELECT COUNT(*) FROM printed_ids_new").fetchone()[0] or 0)
                if after != keys:
                    raise RuntimeError("تعداد کلیدها یکی نشد: %s != %s" % (keys, after))
                bad = conn.execute(
                    "SELECT COUNT(*) FROM printed_ids o LEFT JOIN printed_ids_new n "
                    "ON n.unique_id = o.unique_id WHERE n.unique_id IS NULL "
                    "OR COALESCE(n.printed_at, '') <> COALESCE(o.printed_at, '') "
                    "OR COALESCE(n.printer, '') <> COALESCE(o.printer, '') "
                    "OR COALESCE(n.status, '') <> COALESCE(o.status, '') "
                    "OR COALESCE(n.filename, '') <> COALESCE(o.filename, '')"
                ).fetchone()[0]
                if int(bad or 0):
                    raise RuntimeError("%s کلید در کپی برابر نبود" % bad)
                conn.execute("ALTER TABLE printed_ids RENAME TO printed_ids_old")
                conn.execute("ALTER TABLE printed_ids_new RENAME TO printed_ids")
                conn.execute("RELEASE pack_keys")
                report.update(status="packed", keys=keys)
            except Exception as exc:            # pragma: no cover - محافظ
                conn.execute("ROLLBACK TO pack_keys")
                conn.execute("RELEASE pack_keys")
                report.update(status="error", message=str(exc))
        return report

    def _split_fail_lines(self, batch_runs=50):
        """fail_run_lines → fail_runs + fail_report_lines، با بررسیِ برابری قبل از هر حذف.

        خروجی: {"status": "skipped|migrated|verified|error", "runs": n, "lines": n}
        قاعده‌ها:
        - دسته‌ای و قابل‌ادامه است (INSERT OR IGNORE)؛ بستنِ برنامه وسط کار،
          دفعهٔ بعد از همان‌جا ادامه می‌دهد و چیزی دوباره/نصفه نمی‌ماند.
        - تا وقتی تعدادها و جمعِ طولِ متن‌ها یکی نباشد، جدول قدیمی **حذف/تغییر
          نام نمی‌دهد**.
        - بعد از تغییر نام به fail_run_lines_old، در اجرای بعدی دوباره بررسی
          می‌شود و فقط در صورت برابریِ کامل حذف می‌شود (فضا آزاد شود).
        """
        report = {"status": "skipped", "runs": 0, "lines": 0}
        with _connect(self.db_path) as conn:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if "fail_run_lines_old" in tables:
                # مرحلهٔ پایانی: دوباره بشمار، بعد آزاد کن (فضا به فایل برمی‌گردد)
                if self._same_line_counts(conn, "fail_run_lines_old"):
                    conn.execute("DROP TABLE fail_run_lines_old")
                    report.update(status="verified")
                else:
                    report.update(status="kept")
                return report
            if "fail_run_lines" not in tables:
                return report          # دیتابیس تازه — کاری لازم نیست
            old_lines = int(conn.execute(
                "SELECT COUNT(*) FROM fail_run_lines").fetchone()[0] or 0)
            if not old_lines:
                conn.execute("DROP TABLE fail_run_lines")
                report.update(status="empty")
                return report

        # فاز ۱: کپیِ دسته‌ای (هر دسته یک تراکنش کوتاه)
        offset = 0
        copied_runs = 0
        while True:
            with _connect(self.db_path) as conn:
                keys = [row[0] for row in conn.execute(
                    "SELECT run_key FROM fail_run_lines GROUP BY run_key "
                    "ORDER BY run_key LIMIT ? OFFSET ?", (batch_runs, offset)).fetchall()]
                if not keys:
                    break
                for run_key in keys:
                    rows = conn.execute(
                        "SELECT * FROM fail_run_lines WHERE run_key = ? ORDER BY line_no",
                        (run_key,)).fetchall()
                    first = rows[0]
                    conn.execute(
                        "INSERT OR IGNORE INTO fail_runs(run_key, source_folder, report_name, "
                        "serial, run_date, run_time, line_count) VALUES(?,?,?,?,?,?,?)",
                        (run_key, first["source_folder"], first["report_name"],
                         first["serial"], first["run_date"], first["run_time"], len(rows)))
                    run_id = conn.execute("SELECT id FROM fail_runs WHERE run_key = ?",
                                          (run_key,)).fetchone()[0]
                    conn.executemany(
                        "INSERT OR IGNORE INTO fail_report_lines(run_id, line_no, %s) "
                        "VALUES(?, ?, %s)" % (", ".join(self.FAIL_COLUMNS),
                                              ", ".join("?" * len(self.FAIL_COLUMNS))),
                        [(run_id, row["line_no"],
                          *[row[col] for col in self.FAIL_COLUMNS]) for row in rows])
                copied_runs += len(keys)
            offset += batch_runs

        # فاز ۲: بررسیِ برابری؛ بدون آن هیچ تغییری در جدول قدیمی نمی‌دهیم
        with _connect(self.db_path) as conn:
            if not self._same_line_counts(conn, "fail_run_lines"):
                report.update(status="mismatch", runs=copied_runs)
                return report
            lines = int(conn.execute("SELECT COUNT(*) FROM fail_report_lines").fetchone()[0] or 0)
            conn.execute("INSERT OR REPLACE INTO kv(key, value) VALUES(?, ?)",
                         (self.SPLIT_FLAG, str(lines)))
            conn.execute("DROP INDEX IF EXISTS idx_fail_run_lines_serial")
            conn.execute("ALTER TABLE fail_run_lines RENAME TO fail_run_lines_old")
        report.update(status="migrated", runs=copied_runs, lines=lines)
        return report

    def _same_line_counts(self, conn, old_table):
        """برابریِ کاملِ قدیم و تازه: تعداد کل، تعداد هر دور، و جمعِ طولِ متن‌ها."""
        try:
            old = conn.execute(
                "SELECT COUNT(*) c, COALESCE(SUM(%s), 0) s FROM %s"
                % (self._line_weight_sql(), old_table)).fetchone()
            new = conn.execute(
                "SELECT COUNT(*) c, COALESCE(SUM(%s), 0) s FROM fail_report_lines l"
                % self._line_weight_sql("l")).fetchone()
        except Exception:
            return False
        if int(old["c"]) != int(new["c"]) or int(old["s"]) != int(new["s"]):
            return False
        old_runs = {row[0]: int(row[1]) for row in conn.execute(
            "SELECT run_key, COUNT(*) FROM %s GROUP BY run_key" % old_table)}
        new_runs = {row[0]: int(row[1]) for row in conn.execute(
            "SELECT r.run_key, COUNT(*) FROM fail_report_lines l "
            "JOIN fail_runs r ON r.id = l.run_id GROUP BY r.run_key")}
        return old_runs == new_runs

    def _line_weight_sql(self, prefix=""):
        """جمعِ طولِ همهٔ ستون‌های متنیِ خط — اثر انگشتِ محتوایی برای مقایسه."""
        lead = (prefix + ".") if prefix else ""
        parts = " + ".join("LENGTH(COALESCE(%s%s, ''))" % (lead, col) for col in self.FAIL_COLUMNS)
        return parts + (" + LENGTH(COALESCE(%sline_no, ''))" % lead)

    def record_fail_lines(self, parsed, lines):
        """ذخیرهٔ هر خطای گزارش FAIL = یک رکورد جدا (کلید: نام فایلِ دور)."""
        report_name = str((parsed or {}).get("filename") or "").strip()
        if not report_name or not lines:
            return 0
        serial = str((parsed or {}).get("serial") or "").strip()
        run_date = str((parsed or {}).get("date") or "").strip()
        run_time = str((parsed or {}).get("time") or "").strip()
        source_folder = str((parsed or {}).get("source_folder") or "").strip()
        # اثر انگشت مرکب مانع برخورد نام فایل یکسان در پوشه‌ها/دورهای متفاوت است.
        identity = json.dumps([serial, source_folder, run_date, run_time, report_name],
                              ensure_ascii=False, separators=(",", ":"))
        run_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        with _connect(self.db_path) as conn:
            # پردازش دوبارهٔ همان فایل در همان پوشه/دور → جایگزینی کاملِ همان دور.
            old = conn.execute("SELECT id FROM fail_runs WHERE run_key = ?",
                               (run_key,)).fetchone()
            if old is not None:
                conn.execute("DELETE FROM fail_report_lines WHERE run_id = ?", (old["id"],))
                conn.execute("DELETE FROM fail_runs WHERE id = ?", (old["id"],))
            cursor = conn.execute(
                "INSERT INTO fail_runs(run_key, source_folder, report_name, serial, "
                "run_date, run_time, line_count) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (run_key, source_folder, report_name, serial, run_date, run_time, len(lines)))
            run_id = cursor.lastrowid
            placeholders = ", ".join("?" * len(self.FAIL_COLUMNS))
            conn.executemany(
                "INSERT INTO fail_report_lines(run_id, line_no, %s) VALUES(?, ?, %s)"
                % (", ".join(self.FAIL_COLUMNS), placeholders),
                [(run_id, index, *[str(line.get(col) or "") for col in self.FAIL_COLUMNS])
                 for index, line in enumerate(lines)])
        return len(lines)

    # ستون‌های خروجیِ خطاها — عیناً همان کلیدهای جدولِ قبلی تا نمایش و پل‌ها
    # یک ذره هم عوض نشود (نگهبان: test_db_read_api_unchanged).
    FAIL_VIEW = ("id, run_key, source_folder, report_name, serial, run_date, run_time, "
                 "line_no, step, board, type, device, ideal, ch_p, ch_n, lc, std, "
                 "t_p, t_n, meas, error_pct, result")

    def fail_lines_for_serial(self, serial):
        """همهٔ خطاهای ثبت‌شده برای یک بارکد — مرتب‌شده به ترتیب دورها."""
        value = str(serial or "").strip()
        with _connect(self.db_path) as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT l.id, r.run_key, r.source_folder, r.report_name, r.serial, "
                "r.run_date, r.run_time, l.line_no, l.step, l.board, l.type, l.device, "
                "l.ideal, l.ch_p, l.ch_n, l.lc, l.std, l.t_p, l.t_n, l.meas, l.error_pct, "
                "l.result FROM fail_report_lines l JOIN fail_runs r ON r.id = l.run_id "
                "WHERE r.serial = ? ORDER BY l.id", (value,)).fetchall()]
        # نام فایل خوانا را برای سازگاری پل‌های قبلی با کلید ``file_name`` هم می‌دهیم.
        for row in rows:
            row["file_name"] = row.get("report_name") or ""
        return rows

    def unique_fail_lines_for_serial(self, serial):
        """نمایش یک‌بارهٔ خطاهای یکتای یک بارکد، مستقل از زمان/نام فایلِ دور.

        لاگ خام هر دور در جدول تازه و ``fail_lines_for_serial`` می‌ماند؛ جدول قدیمی
        اصلاً خوانده یا تغییر داده نمی‌شود. در گزارش، خطاهای با پوشه و مقادیر خط
        یکسان ادغام می‌شوند؛ ردیف آخر زمان آخرین دور و ``repeat_count`` شمار تکرار را می‌دهد.
        """
        rows = self.fail_lines_for_serial(serial)
        positions = {}
        unique = []
        for row in rows:
            signature = (" ".join(str(row.get("source_folder") or "").split()).casefold(),) + tuple(
                " ".join(str(row.get(key) or "").split()).casefold()
                for key in self.FAIL_COLUMNS)
            if signature in positions:
                index = positions[signature]
                repeats = unique[index]["repeat_count"] + 1
                latest = dict(row)
                latest["repeat_count"] = repeats
                unique[index] = latest
            else:
                positions[signature] = len(unique)
                item = dict(row)
                item["repeat_count"] = 1
                unique.append(item)
        return unique

    # ---- تاریخچه ----
    def history(self, limit=500, search="", days=None):
        sql = "SELECT " + EVENT_SELECT + " FROM events"
        where = []
        params = []
        if days is not None and int(days) > 0:
            since = period_since(int(days))
            if since:
                where.append("created_at >= ?")
                params.append(since)
        if search:
            where.append("(unique_id LIKE ? OR filename LIKE ? OR status LIKE ?"
                         " OR result LIKE ? OR detail LIKE ? OR user LIKE ? OR serial LIKE ?"
                         " OR test_date LIKE ? OR test_time LIKE ? OR test_status LIKE ?"
                         " OR confirmer LIKE ? OR approval_reason LIKE ?)")
            like = f"%{search}%"
            params.extend([like] * 12)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with _connect(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def history_for_serial(self, serial):
        value = str(serial or "").strip()
        if not value:
            return []
        with _connect(self.db_path) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT " + EVENT_SELECT + " FROM events WHERE serial = ? ORDER BY id DESC",
                (value,))]

    # ---- بازهٔ شمارش (۱.۴۷.۰) ----
    def period_days(self):
        return normalize_period(self.get_kv(PERIOD_KEY, str(DEFAULT_PERIOD)))

    def set_period_days(self, value):
        days = normalize_period(value)
        self.set_kv(PERIOD_KEY, str(days))
        return days

    def stats(self, since=None, days=None):
        """شمارش نتیجه‌ها — با بازه (پیشانه از نیمه‌شب؛ None = همه).

        ``printed`` همان معنای قبلی را دارد (همهٔ لیبل‌های چاپ‌شده) و برای
        تفکیک، ``pass_printed``/``fail_printed``/``witness`` هم برمی‌گردد.
        """
        if since is None and days is not None:
            since = period_since(days)
        where, params = (" WHERE created_at >= ?", [since]) if since else ("", [])
        with _connect(self.db_path) as conn:
            # کادر آمار کلِ سیستم را می‌شمارد (نه یک کاربر) و با ایندکسِ پوشای
            # `idx_events_result_all` انجام می‌شود (اندازه‌گیری: ۲۹۴.۷ → ۱۷.۷ ms).
            rows = conn.execute(
                "SELECT result, COALESCE(status, '') status, COUNT(*) c FROM events"
                + where + " GROUP BY result, status", params).fetchall()
        counts = {"printed": 0, "pass_printed": 0, "fail_printed": 0, "witness": 0,
                  "failed": 0, "duplicates": 0, "errors": 0, "skipped_empty": 0,
                  "missing_field": 0, "incomplete": 0, "total": 0}
        for row in rows:
            result = str(row["result"] or "")
            number = int(row["c"] or 0)
            counts["total"] += number
            if result == "printed":
                counts["printed"] += number
                if str(row["status"]).strip().upper() == "FAIL":
                    counts["fail_printed"] += number
                else:
                    counts["pass_printed"] += number
            elif result == "witness":
                counts["witness"] += number
            elif result == "failed":
                counts["failed"] += number
            elif result == "duplicate":
                counts["duplicates"] += number
            elif result == "error":
                counts["errors"] += number
            elif result == "skipped_empty":
                counts["skipped_empty"] += number
            elif result == "missing_field":
                counts["missing_field"] += number
            elif result == "incomplete":
                counts["incomplete"] += number
        counts["days"] = self.period_days() if days is None else normalize_period(days)
        counts["period_label"] = period_label(counts["days"])
        counts["since"] = since or ""
        return counts

    # ---- پروندهٔ یک کاربر (۱.۴۷.۰) ----
    def user_profile(self, username, since=None, recent_days=7, recent_limit=500):
        """همه‌چیزِ یک کاربر از تاریخچهٔ چاپ: چند تست، چند OK/FAIL/شاهد، آخرین کارها."""
        name = _clean_user(username)
        try:
            limit = max(1, min(int(recent_limit), 5000))
        except (TypeError, ValueError):
            limit = 500
        where = " WHERE LOWER(user) = LOWER(?)"
        params = [name]
        if since:
            where += " AND created_at >= ?"
            params.append(since)
        # ۱.۶۶.۱۱۴: «جمع روزانه» فقط وقتی استفاده می‌شود که کش به‌روز باشد **و**
        # بازهٔ زمانی از نیمه‌شب شروع شود (چون کش روزانه است و نمی‌تواند برشِ
        # وسطِ روز را دقیق بدهد). در غیر این صورت از تاریخچهٔ خام خوانده می‌شود —
        # عدد همیشه درست است، فقط کندتر.
        daily = self._daily_is_ready() and _at_day_boundary(since)
        daily_params = [name.lower()]
        daily_where = " WHERE username = ?"
        if since:
            daily_where += " AND day >= substr(?, 1, 10)"
            daily_params.append(since)
        with _connect(self.db_path) as conn:
            if daily:
                # ۱.۶۶.۱۱۴: شمارشِ نتیجه‌ها از «جمع روزانه» (چند ده ردیف) به‌جای
                # اسکنِ همهٔ رویدادهای کاربر. عدد دقیقاً همان است (تستِ برابری دارد).
                rows = conn.execute(
                    "SELECT result, status, SUM(total) c FROM stats_daily"
                    + daily_where + " GROUP BY result, status", daily_params).fetchall()
            else:
                rows = conn.execute(
                    "SELECT result, COALESCE(status, '') status, COUNT(*) c FROM events"
                    + where + " GROUP BY result, status", params).fetchall()
            if daily:
                # تعداد کل رویدادها از جمعِ روزانه؛ «لیبل‌های یکتا» از ایندکسِ
                # اختصاصی (هر دو عدد دقیقاً همان قبلی‌اند).
                total_now = conn.execute(
                    "SELECT COALESCE(SUM(total), 0) c FROM stats_daily" + daily_where,
                    daily_params).fetchone()
                uniques = conn.execute(
                    "SELECT COUNT(DISTINCT CASE WHEN COALESCE(unique_id, '') <> '' "
                    "THEN unique_id END) u FROM events" + where, params).fetchone()
                totals = {"c": total_now["c"] if total_now else 0,
                          "u": uniques["u"] if uniques else 0}
            else:
                totals = conn.execute(
                    "SELECT COUNT(*) c, COUNT(DISTINCT CASE WHEN COALESCE(unique_id, '') <> '' "
                    "THEN unique_id END) u FROM events" + where, params).fetchone()
            first_last = conn.execute(
                "SELECT MIN(created_at) a, MAX(created_at) b FROM events" + where,
                params).fetchone()
            if daily:
                print_params = [name.lower()]
                print_where = " WHERE username = ? AND printer <> ''"
                if since:
                    print_where += " AND day >= substr(?, 1, 10)"
                    print_params.append(since)
                printers = [dict(r) for r in conn.execute(
                    "SELECT printer, SUM(total) c FROM stats_daily" + print_where +
                    " GROUP BY printer ORDER BY c DESC LIMIT 5", print_params).fetchall()]
            else:
                printers = conn.execute(
                    "SELECT printer, COUNT(*) c FROM events" + where +
                    " AND COALESCE(printer, '') <> '' GROUP BY printer ORDER BY c DESC LIMIT 5",
                    params).fetchall()
            recent = conn.execute(
                "SELECT " + EVENT_SELECT + " FROM events" + where +
                " ORDER BY id DESC LIMIT ?",
                params + [limit]).fetchall()
        counts = {"pass_printed": 0, "fail_printed": 0, "witness": 0, "failed": 0,
                  "duplicates": 0, "errors": 0, "skipped_empty": 0, "printed": 0}
        for row in rows:
            result, number = str(row["result"] or ""), int(row["c"] or 0)
            if result == "printed":
                counts["printed"] += number
                key = "fail_printed" if str(row["status"]).strip().upper() == "FAIL" else "pass_printed"
            elif result == "witness":
                key = "witness"
            elif result == "failed":
                key = "failed"
            elif result == "duplicate":
                key = "duplicates"
            elif result == "error":
                key = "errors"
            elif result == "skipped_empty":
                key = "skipped_empty"
            else:
                continue
            counts[key] += number
        counts.update({
            "user": name,
            "tests": counts["pass_printed"] + counts["fail_printed"],
            "total_events": int(totals["c"] or 0),
            "unique_ids": int(totals["u"] or 0),
            "first_at": (first_last["a"] if first_last else "") or "",
            "last_at": (first_last["b"] if first_last else "") or "",
            "printers": [{"printer": r["printer"], "count": int(r["c"])} for r in printers],
            "recent": [dict(r) for r in recent],
            "recent_days": self._daily_counts(name, recent_days),
        })
        return counts

    def _daily_counts(self, username, days=7):
        """تعداد چاپ‌های هر روز همین کاربر (برای نمودار کوچک پرونده)."""
        days = max(1, min(int(days or 7), 60))
        today = date.today()
        start = today - timedelta(days=days - 1)
        since = datetime.combine(start, datetime.min.time()).isoformat(timespec="seconds")
        daily = self._daily_is_ready() and _at_day_boundary(since)
        with _connect(self.db_path) as conn:
            if daily:
                rows = conn.execute(
                    "SELECT day d, SUM(total) c FROM stats_daily"
                    " WHERE username = ? AND day >= substr(?, 1, 10)"
                    " AND result IN ('printed', 'witness') GROUP BY day",
                    (str(username or "").strip().lower(), since)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT substr(created_at, 1, 10) d, COUNT(*) c FROM events"
                    " WHERE LOWER(user) = LOWER(?) AND created_at >= ?"
                    " AND result IN ('printed', 'witness')"
                    " GROUP BY d", (username, since)).fetchall()
        found = {str(r["d"]): int(r["c"]) for r in rows}
        out = []
        for index in range(days):
            day = start + timedelta(days=index)
            key = day.isoformat()
            out.append({"date": key, "count": found.get(key, 0)})
        return out

    def clear_history(self):
        """۱.۵۱.۰: پاک‌کردن کامل تاریخچهٔ چاپ (فقط برای ادمین)."""
        with _connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM events")
            # ۱.۶۶.۱۱۴: «جمع روزانه» یک کش است؛ با پاک‌شدنِ تاریخچه باید صفر شود،
            # وگرنه بعد از «پاک‌کردن تاریخچه» عددهای قبلی نشان داده می‌شد.
            conn.execute("DELETE FROM stats_daily")
            self._set_daily_marker(conn, 0, False)
            return cur.rowcount

    def export_csv(self, path):
        rows = self.history(limit=10**9)
        fields = ["id", "created_at", "result", "status", "print_status", "print_error",
                  "unique_id", "filename", "printer", "detail",
                  "user", "serial", "test_date", "test_time", "test_status",
                  "confirmer", "approval_reason"]
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for r in rows:
                row = dict(r)
                row["print_status"] = "چاپ شد" if int(row.get("printed") or 0) else "چاپ نشد"
                writer.writerow({k: _csv_cell(row.get(k, "")) for k in fields})
        return len(rows)

    # ---- تلاش دوباره برای چاپ‌های ناموفق ----
    def failed_items(self):
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT DISTINCT unique_id, filename FROM events WHERE result='failed'").fetchall()
        return [dict(r) for r in rows]
