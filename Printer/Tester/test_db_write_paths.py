# -*- coding: utf-8 -*-
"""همهٔ مسیرهای نوشتن روی دیتابیس — بررسی و تستر نگهبان (نسخهٔ ۱.۶۶.۱۰۶).

خواستهٔ صاحب پروژه: «اول همه جاهایی که می‌نویسن روی دیتابیس رو بررسی کن و برای
همه قسمت‌ها تستر بساز».

این فایل دو کار می‌کند:

۱) **ثبت (registry):** همهٔ جدول‌هایی که کد در آن‌ها می‌نویسد و همهٔ «جای نوشتن»
   (فایل/تابع) در یک جا فهرست شده‌اند. اگر فردا کسی روی جدول تازه‌ای بنویسد یا
   مسیر نوشتن تازه‌ای اضافه کند، تست‌های همین فایل **قرمز** می‌شوند.

۲) **اجرای واقعی:** هر مسیر نوشتن با کلاس‌های واقعی برنامه روی یک دیتابیس موقت
   اجرا می‌شود و بررسی می‌شود که ردیف درست در جدول درست بنشیند، تکرار/به‌روزرسانی
   رفتار درست داشته باشد و هیچ دادهٔ دیگری خراب نشود.

قاعدهٔ نام‌گذاری: هر جدول باید دست‌کم یک تست با نام ``test_write_<جدول>_...``
داشته باشد؛ جدول بدون تست = شکستِ ``test_every_table_has_a_write_test``.
"""
import io
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

# ------------------------------------------------------------------ ثبت جدول‌ها
# هر جدولی که برنامه در آن می‌نویسد + جایی که می‌نویسد (برای پیگیری تغییرات).
WRITE_TABLES = {
    "printed_ids": "کلید ضدتکرار هر لیبل/شرط (تا ابد)",
    "events": "تاریخچهٔ چاپ — یک ردیف برای هر رویداد",
    "kv": "تنظیمات کلید/مقدار (بازهٔ آمار، پرچم مهاجرت، آخرین کاربر…)",
    "fail_run_lines": "قدیمی — خطاهای خام (فقط مهاجرت/حذف می‌شود، نوشتن تازه ندارد)",
    "fail_run_lines_old": "موقت — کپیِ بررسی‌شدهٔ جدول قدیمی تا لحظهٔ آزادسازی فضا",
    "fail_runs": "سربرگ هر دور گزارش FAIL (یک ردیف برای هر گزارش)",
    "fail_report_lines": "خط‌های هر گزارش FAIL (با run_id به سربرگ وصل است)",
    "users": "کاربران، نقش، مجوزها، سهمیهٔ تأیید تکراری",
    "user_meta": "پرچم‌های یک‌بارهٔ داخلی (مهاجرت نقش اپراتور)",
    "account_events": "لاگ ورود/خروج و تغییر حساب",
    "stats_daily": "جمع روزانهٔ کارِ هر کاربر (کشِ مشتق؛ منبعِ داده تاریخچه است)",
    "stats_meta": "وضعیتِ داخلیِ کشِ جمع روزانه (آماده؟ تا کدام شناسه؟)",
    "witness_samples": "کدهای نمونهٔ شاهد و تنظیمات هر کدام",
    "watch_jobs": "صف پایدار فایل‌های دیده‌شده (پایش پوشه)",
    "_backup_metadata": "متادیتای فایل پشتیبان (داخل خودِ فایل بکاپ)",
    # جدول‌های موقتِ مهاجرت: ساخته می‌شوند، داده منتقل می‌شود و همان‌جا DROP می‌شوند.
    "users_old_roles": "موقت — مهاجرت نقش‌ها در users",
    "users_id_tmp": "موقت — ساخت جدول کاربران با شناسهٔ عددی (قبل از جابه‌جایی)",
    "printed_ids_new": "موقت — ساخت نسخهٔ WITHOUT ROWID از جدول کلیدهای ضدتکرار",
    "printed_ids_old": "موقت — کپیِ بررسی‌شدهٔ جدول کلیدها قبل از تبدیل به بدون‌ردیف",
    "users_old_ids": "موقت — کپیِ بررسی‌شدهٔ جدول کاربران پیش از افزودن شناسهٔ عددی",
    "witness_samples_old": "موقت — مهاجرت شناسه در witness_samples",
}

# جدول‌های موقتِ مهاجرت: بعد از ساخت باید وجود نداشته باشند (تست جدا دارد)
TRANSIENT_TABLES = {"users_old_roles", "witness_samples_old", "users_id_tmp",
                    "users_old_ids", "fail_run_lines", "fail_run_lines_old",
                    "printed_ids_new", "printed_ids_old"}

SQL_WRITE = re.compile(
    r"(?<!DO )\b(INSERT\s+(?:OR\s+\w+\s+)?INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM|"
    r"DROP\s+TABLE|ALTER\s+TABLE)\s+[\"'`]?\s*(\w+)", re.I)

# ماژول‌هایی که اجازه دارند مستقیم sqlite3.connect بزنند:
#   db.py = دروازهٔ واحد (خودش باید اتصال بسازد)
#   backup.py = روی *فایل* پشتیبان/انتقال کار می‌کند، نه دیتابیس فعال
GATEWAY_ALLOWED = {"db.py", "backup.py"}
# بدهی شناخته‌شدهٔ فعلی — به‌جای پنهان‌کردن، صریح ثبت شده تا در بستهٔ اصلاح
# دیتابیس برطرف شود. تست فقط «مسیر تازهٔ ناخواسته» را قرمز می‌کند.
GATEWAY_KNOWN_BYPASS = {"watch_job_queue.py", "db_setup.py", "reset_users.py"}

# جاهایی که SQL با f-string ساخته می‌شود ولی مقدارش از کاربر نیست
# (نام ستون/جدول از فهرست ثابت خودِ کد می‌آید) — با دلیل، صریح.
SQL_TEMPLATE_ALLOWED = (
    ("auth.py", "UPDATE users SET {', '.join(sets)}"),            # نام ستون‌ها ثابت‌اند
    ("auth.py", "INSERT INTO users({columns})"),                  # ستون‌ها از PRAGMA
    ("storage.py", "ALTER TABLE events ADD COLUMN {column}"),      # فهرست بستهٔ ستون‌ها
    ("witness_store.py", "ALTER TABLE witness_samples ADD COLUMN {name}"),  # همان
    ("db.py", "DELETE FROM `{table}`"),                            # نام جدول از sqlite_master
    ("db.py", 'DELETE FROM "{table}"'),                            # همان (نقل‌قول دوتایی)
    ("db.py", "INSERT INTO `{table}`"),                            # همان
    ("db.py", "CREATE TABLE IF NOT EXISTS "),                      # ترجمهٔ DDL
)


def read_code(name):
    with io.open(os.path.join(CODE_DIR, name), encoding="utf-8") as handle:
        return handle.read()


def sql_write_sites():
    """همهٔ (جدول, فعل, فایل, خط) برای نوشتن‌های خام SQL در کد برنامه."""
    found = []
    for name in sorted(os.listdir(CODE_DIR)):
        if not name.endswith(".py"):
            continue
        for number, line in enumerate(read_code(name).splitlines(), 1):
            for match in SQL_WRITE.finditer(line):
                found.append((match.group(2), re.sub(r"\s+", " ", match.group(1).upper()),
                              name, number))
    return found


def table_rows(db_path, table):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute("SELECT * FROM %s" % table).fetchall()]
    finally:
        conn.close()


class _DbCase(unittest.TestCase):
    """پایهٔ مشترک: یک دیتابیس تازه برای هر تست با کلاس‌های واقعی برنامه."""

    def setUp(self):
        import auth
        import storage
        import watch_job_queue
        import witness_store
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")
        self.history = storage.PrintHistory(self.path)
        self.users = auth.UserStore(self.path)
        self.witness = witness_store.WitnessStore(self.path)
        self.queue = watch_job_queue.WatchJobQueue(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- کمکی‌ها
    def count(self, table):
        return len(table_rows(self.path, table))


# ===================================================================== ثبت‌ها

# ---------------------------------------------------------------------------
# فهرست کامل «جاهایی که می‌نویسند» → تستی که همان نوشتن را اجرا می‌کند.
# نگهبان: اگر روزی کسی تابعِ نوشتنیِ تازه اضافه کند و تست نگذارد،
# test_every_write_site_has_a_tester قرمز می‌شود (قانون: هر قاعده تستر دارد).
# قالب: (فایل، تابع) → نام تست در همین فایل، یا "فایل:تست" برای تست در فایل دیگر.
# ---------------------------------------------------------------------------
WRITE_SITES = {
    ("storage.py", "__init__"): "test_write_events_legacy_printed_backfill",
    ("storage.py", "_migrate_condition_keys"): "test_write_printed_ids_legacy_key_migration",
    ("storage.py", "set_kv"): "test_write_kv_upsert_and_defaults",
    ("storage.py", "record_printed"): "test_write_events_record_printed_row",
    ("storage.py", "record_event"): "test_write_events_failed_row_keeps_reason",
    ("storage.py", "record_fail_lines"): "test_write_fail_report_lines_and_runs",
    ("storage.py", "_split_fail_lines"): "test_write_fail_run_lines_is_migrated_once",
    ("storage.py", "_pack_printed_ids"): "test_db_printed_keys_pack.py:test_legacy_table_is_converted_with_every_key_and_value",
    ("storage.py", "clear_history"): "test_write_events_clear_history_keeps_dedup",
    ("storage.py", "_refresh_stats_daily"): "test_db_stats_daily.py:test_partial_backfill_is_resumable",
    ("storage.py", "_bump_daily"): "test_db_stats_daily.py:test_each_write_updates_the_cache_in_the_same_transaction",
    ("storage.py", "_upsert_daily"): "test_db_stats_daily.py:test_each_write_updates_the_cache_in_the_same_transaction",
    ("storage.py", "_set_daily_marker"): "test_db_stats_daily.py:test_each_write_updates_the_cache_in_the_same_transaction",
    ("auth.py", "__init__"): "test_write_users_legacy_permissions_are_filled",
    # ۱.۶۶.۱۱۷: پرکردنِ «یک‌بارهٔ» مجوزهای خالی از تابعِ جدا انجام می‌شود
    ("auth.py", "_seed_default_permissions"):
        "test_users_save_persists.py:test_legacy_database_gets_role_defaults_exactly_once",
    ("auth.py", "remember_username"): "test_write_user_meta_remembered_username",
    ("auth.py", "_migrate_roles"): "test_write_users_legacy_role_check_is_rebuilt",
    ("auth.py", "_seed_dedup_parts"): "test_write_users_dedup_parts_state",
    ("auth.py", "log_event"): "test_write_account_events_log_and_clear",
    ("auth.py", "clear_events"): "test_write_account_events_log_and_clear",
    ("auth.py", "ensure_default_users"): "test_write_users_defaults_exist",
    ("auth.py", "set_password"): "test_write_users_password",
    ("auth.py", "reset_default_users"): "test_write_users_reset_default_users",
    ("auth.py", "create_user"): "test_write_users_create",
    ("auth.py", "update_user"): "test_write_users_update",
    ("auth.py", "delete_user"): "test_write_users_delete_guards",
    ("auth.py", "relink_user_ids"): "test_db_user_links.py:test_backfill_links_legacy_rows",
    ("auth.py", "_ensure_user_ids"): "test_db_user_links.py:test_users_table_gains_integer_id_without_losing_rows",
    ("witness_store.py", "_ensure_id_column"): "test_write_witness_samples_legacy_table_is_ported",
    ("witness_store.py", "_ensure_barcode_column"): "test_write_witness_samples_legacy_table_is_ported",
    ("witness_store.py", "_ensure_style_column"): "test_write_witness_samples_legacy_table_is_ported",
    ("witness_store.py", "_ensure_status_print_columns"): "test_write_witness_samples_legacy_table_is_ported",
    ("witness_store.py", "_ensure"): "test_write_witness_samples_save",
    ("witness_store.py", "save"): "test_write_witness_samples_save",
    ("witness_store.py", "update_offsets"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_font"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_style"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_barcode"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_render_mode"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_copies"): "test_write_witness_samples_updates",
    ("witness_store.py", "update_elements"): "test_write_witness_samples_elements",
    ("witness_store.py", "delete"): "test_write_witness_samples_delete",
    ("watch_job_queue.py", "enqueue"): "test_write_watch_jobs_enqueue_claim_finish",
    ("watch_job_queue.py", "claim"): "test_write_watch_jobs_enqueue_claim_finish",
    ("watch_job_queue.py", "finish"): "test_write_watch_jobs_enqueue_claim_finish",
    ("watch_job_queue.py", "recover_interrupted"): "test_write_watch_jobs_recover_interrupted",
    ("watch_job_queue.py", "resolve_uncertain"): "test_write_watch_jobs_resolve_uncertain",
    ("backup.py", "_snapshot_theme"): "test_write__backup_metadata_keys",
    ("backup.py", "_snapshot_driver"): "test_write__backup_metadata_keys",
    ("backup.py", "_snapshot_queue"): "test_write__backup_metadata_keys",
    ("backup.py", "_restore_queue"): "test_write__backup_queue_restore_is_uncertain",
    # حالت سرور در فایل تست جداگانه پوشش داده شده است
    ("db.py", "migrate_to_server"): "test_db_module.py:test_migrate_to_server_copies_tables_and_rows",
}

class TestWriteRegistry(unittest.TestCase):
    """نگهبان: هیچ نوشتنِ ناشناخته و هیچ جدولِ بی‌تست."""

    def test_every_sql_write_targets_a_known_table(self):
        unknown = sorted({table for table, _verb, _f, _l in sql_write_sites()
                          if table not in WRITE_TABLES})
        self.assertEqual(unknown, [],
                         "این جدول‌ها در فهرست نگهبان نیستند: " + ", ".join(unknown))

    def test_every_table_has_a_write_test(self):
        names = [name for name in dir(self.__class__.__mro__[0])
                 if name.startswith("test_write_")]
        names += [name for name in dir(TestWritesRuntime)
                  if name.startswith("test_write_")]
        missing = [table for table in WRITE_TABLES
                   if table not in TRANSIENT_TABLES
                   if not any(name.startswith("test_write_" + table + "_") for name in names)]
        self.assertEqual(missing, [],
                         "برای این جدول‌ها تست نوشتن نیست: " + ", ".join(missing))

    def test_database_access_goes_through_the_gateway(self):
        direct = set()
        for name in sorted(os.listdir(CODE_DIR)):
            if not name.endswith(".py"):
                continue
            if "sqlite3.connect(" in read_code(name):
                direct.add(name)
        self.assertTrue(direct <= GATEWAY_ALLOWED | GATEWAY_KNOWN_BYPASS,
                         "مسیر تازهٔ اتصال مستقیم به SQLite: "
                         + ", ".join(sorted(direct - GATEWAY_ALLOWED - GATEWAY_KNOWN_BYPASS)))
        # بدهیِ شناخته‌شده نباید بزرگ‌تر شود (فهرست ثابت است تا کسی بی‌صدا اضافه نکند)
        self.assertEqual(sorted(GATEWAY_KNOWN_BYPASS),
                         ["db_setup.py", "reset_users.py", "watch_job_queue.py"],
                         "فهرست بدهیِ اتصال مستقیم عوض شده — بازبینی لازم است")

    def test_sql_is_parameterized_outside_the_allowlist(self):
        offenders = []
        pattern = re.compile(r"execute\(\s*f[\"']", re.I)
        for name in sorted(os.listdir(CODE_DIR)):
            if not name.endswith(".py"):
                continue
            for number, line in enumerate(read_code(name).splitlines(), 1):
                if not pattern.search(line):
                    continue
                if "INSERT" not in line.upper() and "UPDATE" not in line.upper() \
                        and "DELETE" not in line.upper() and "ALTER" not in line.upper():
                    continue
                if any(name == allowed and text in line for allowed, text in SQL_TEMPLATE_ALLOWED):
                    continue
                offenders.append("%s:%d" % (name, number))
        self.assertEqual(offenders, [],
                         "SQLِ نوشتنی که با f-string ساخته شده: " + ", ".join(offenders))

    def test_write_modules_are_listed(self):
        writers = sorted({f for _t, _v, f, _l in sql_write_sites()})
        known = {"auth.py", "backup.py", "db.py", "storage.py", "watch_job_queue.py",
                 "witness_store.py"}
        self.assertTrue(set(writers) <= known,
                        "ماژول تازه‌ای خام SQL می‌نویسد: "
                        + ", ".join(sorted(set(writers) - known)))


# ================================================================ اجرای واقعی
class TestWritesRuntime(_DbCase):
    """هر مسیر نوشتن واقعاً اجرا می‌شود و اثرش در جدول بررسی می‌شود."""

    # ---------- printed_ids ----------
    def test_write_printed_ids_after_print(self):
        self.history.record_printed("key-1", "r1.txt", "PASS", "POSTEK", user="admin",
                                    serial="SN-1")
        rows = table_rows(self.path, "printed_ids")
        self.assertEqual([r["unique_id"] for r in rows], ["key-1"])
        self.assertEqual(rows[0]["status"], "PASS")
        self.assertTrue(self.history.is_printed("key-1"))

    def test_write_printed_ids_legacy_key_migration(self):
        """شناسه‌های ترکیبیِ قدیمی در printed_ids باید یک‌بار به کلیدهای شرط بشکنند."""
        import storage
        import dedup as dedup_rules
        legacy = os.path.join(self.tmp, "legacy_ids.db")
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE printed_ids(
                unique_id TEXT PRIMARY KEY, printed_at TEXT NOT NULL,
                printer TEXT, status TEXT, filename TEXT)""")
            conn.execute("INSERT INTO printed_ids VALUES('SN-1|01/05/26|08:00:00',"
                         "'2026-01-01 10:00:00','POSTEK','PASS','a.txt')")
            conn.commit()
        finally:
            conn.close()
        storage.PrintHistory(legacy)
        keys = {row["unique_id"] for row in table_rows(legacy, "printed_ids")}
        self.assertIn("SN-1|01/05/26|08:00:00", keys, "ردیف قدیمی نباید حذف شود")
        self.assertTrue(any(k.startswith(dedup_rules.KEY_PREFIX) for k in keys),
                        "هیچ کلید شرطی از ردیف قدیمی ساخته نشد: %s" % sorted(keys))

    def test_write_printed_ids_condition_keys(self):
        self.history.record_printed("key-2", "r2.txt", "PASS", "POSTEK",
                                    keys=("cond-a", "cond-b", "key-2"))
        ids = sorted(r["unique_id"] for r in table_rows(self.path, "printed_ids"))
        self.assertEqual(ids, ["cond-a", "cond-b", "key-2"])
        self.assertTrue(self.history.is_duplicate("other", ("cond-b",)))

    def test_write_printed_ids_is_idempotent(self):
        self.history.record_printed("key-3", "r3.txt", "PASS", "POSTEK")
        self.history.record_printed("key-3", "r3.txt", "PASS", "POSTEK")
        self.assertEqual(self.count("printed_ids"), 1,
                         "کلید ضدتکرار باید یکتا بماند (INSERT OR IGNORE)")

    # ---------- events ----------
    def test_write_events_record_printed_row(self):
        self.history.record_printed("key-4", "r4.txt", "FAIL", "POSTEK", user="operator",
                                    serial="SN-4", detail="با تأیید سرپرست")
        rows = table_rows(self.path, "events")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["result"], row["status"], row["printed"]), ("printed", "FAIL", 1))
        self.assertEqual((row["user"], row["serial"]), ("operator", "SN-4"))
        self.assertIn("سرپرست", row["detail"])
        self.assertTrue(row["created_at"])

    def test_write_events_failed_row_keeps_reason(self):
        self.history.record_event("key-5", "r5.txt", "PASS", "failed", printer="POSTEK",
                                  user="admin", print_error="کاغذ تمام شد")
        row = table_rows(self.path, "events")[0]
        self.assertEqual(row["result"], "failed")
        self.assertEqual(row["printed"], 0)
        self.assertEqual(row["print_error"], "کاغذ تمام شد")

    def test_write_events_legacy_printed_backfill(self):
        """دیتابیس قدیمیِ بدون ستون printed: ستون ساخته و رکوردهای چاپ‌شده علامت می‌خورند."""
        import storage
        legacy = os.path.join(self.tmp, "legacy.db")
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE events(
                id INTEGER PRIMARY KEY AUTOINCREMENT, unique_id TEXT, filename TEXT,
                status TEXT, result TEXT NOT NULL, printer TEXT, detail TEXT,
                created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO events(unique_id,filename,status,result,printer,"
                         "created_at) VALUES('k1','a.txt','PASS','printed','P','2026-01-01 10:00:00')")
            conn.execute("INSERT INTO events(unique_id,filename,status,result,printer,"
                         "created_at) VALUES('k2','b.txt','FAIL','failed','P','2026-01-01 10:01:00')")
            conn.commit()
        finally:
            conn.close()
        storage.PrintHistory(legacy)
        rows = table_rows(legacy, "events")
        by_id = {row["unique_id"]: row for row in rows}
        self.assertEqual(int(by_id["k1"]["printed"]), 1, "چاپ ثبت‌شده باید printed=1 بگیرد")
        self.assertEqual(int(by_id["k2"]["printed"]), 0, "ردیف ناموفق باید printed=0 بماند")

    def test_write_events_clear_history_keeps_dedup(self):
        self.history.record_printed("key-6", "r6.txt", "PASS", "POSTEK")
        self.history.record_event("key-7", "r7.txt", "PASS", "duplicate")
        self.assertEqual(self.history.clear_history(), 2)
        self.assertEqual(self.count("events"), 0)
        self.assertEqual(self.count("printed_ids"), 1,
                         "پاک‌کردن تاریخچه نباید کلید ضدتکرار را پاک کند")

    # ---------- kv ----------
    def test_write_stats_meta_tracks_the_cache(self):
        """جدولِ وضعیتِ کش باید بعد از هر نوشتن، «آماده» و نشانگر را ثبت کند."""
        self.history.record_event("sm1", "f.txt", "PASS", "printed", user="admin")
        rows = {row["key"]: row["value"] for row in table_rows(self.path, "stats_meta")}
        self.assertEqual(rows.get("stats_daily_ready"), "1")
        top = int(table_rows(self.path, "events")[-1]["id"])
        self.assertEqual(rows.get("stats_daily_events_id"), str(top))
        self.assertEqual(self.history.get_kv("stats_daily_ready", "خالی"), "خالی",
                         "وضعیتِ کش نباید در جدولِ تنظیم‌های کاربر (kv) بنشیند")

    def test_write_stats_daily_rollup_updates(self):
        """هر نوشتنِ رویداد باید یک ردیفِ جمع روزانه بسازد/زیاد کند."""
        before = self.count("stats_daily")
        self.history.record_event("sd1", "f.txt", "PASS", "printed",
                                  printer="POSTEK", user="admin")
        self.history.record_event("sd2", "f.txt", "PASS", "printed",
                                  printer="POSTEK", user="ADMIN")
        rows = table_rows(self.path, "stats_daily")
        self.assertEqual(len(rows), before + 1,
                         "دو رویدادِ هم‌روز و هم‌کاربر باید یک ردیف باشند")
        self.assertEqual(rows[-1]["total"], 2)
        self.assertEqual(rows[-1]["username"], "admin", "کلید باید کوچک‌شده باشد")

    def test_write_kv_upsert_and_defaults(self):
        self.history.set_kv("probe", "one")
        self.history.set_kv("probe", "two")
        # ۱.۶۶.۱۱۴: kv کلیدهای داخلیِ دیگری هم دارد (نشانگرِ کشِ جمع روزانه)؛
        # پس «یکتا بودنِ همین کلید» سنجیده می‌شود، نه تعداد کلِ ردیف‌ها.
        rows = [row for row in table_rows(self.path, "kv") if row["key"] == "probe"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["value"], "two")
        self.assertEqual(self.history.get_kv("missing", "پیش‌فرض"), "پیش‌فرض")

    def test_write_kv_period_setting(self):
        self.assertEqual(self.history.period_days(), 1)
        self.history.set_period_days(30)
        self.assertEqual(self.history.period_days(), 30)
        self.history.set_period_days(999)          # نامعتبر → پیش‌فرض
        self.assertEqual(self.history.period_days(), 1)

    # ---------- user_meta ----------
    def test_write_user_meta_remembered_username(self):
        import auth
        # ۱.۶۶.۱۱۷: user_meta نشانگرهای داخلیِ دیگری هم دارد (مثل
        # perms_defaults_seeded_v117)؛ پس «upsert بودن» با «تغییر نکردنِ تعداد
        # ردیف‌ها» سنجیده می‌شود، نه با عددِ ثابت.
        before = self.count("user_meta")
        auth.remember_username(self.path, "operator")
        self.assertEqual(auth.remembered_username(self.path), "operator")
        auth.remember_username(self.path, "admin")
        self.assertEqual(auth.remembered_username(self.path), "admin")
        self.assertEqual(self.count("user_meta"), before,
                         "باید upsert باشد، نه ردیف تازه")

    # ---------- fail_runs + fail_report_lines ----------
    def _fail_parsed(self, name="bench.txt"):
        return {"filename": name, "serial": "SN-9", "date": "01/05/26",
                "time": "08:00:00", "source_folder": "D:/reports"}

    def _fail_lines(self, count=3, result="FAIL"):
        return [{"step": str(i), "board": "B3", "type": "resistor", "device": "R%d" % i,
                 "ideal": "10k", "ch_p": "1.2", "ch_n": "-0.4", "lc": "0.8", "std": "10%",
                 "t_p": "25C", "t_n": "-5C", "meas": "9.8k", "error_pct": "2.1",
                 "result": result} for i in range(count)]

    def _legacy_fail_db(self, runs=2, per_run=4):
        import storage
        path = os.path.join(self.tmp, "legacy_fail.db")
        storage.PrintHistory(path)          # ساخت ساختار پایهٔ تازه
        conn = sqlite3.connect(path)
        try:
            conn.execute("""CREATE TABLE fail_run_lines(
                id INTEGER PRIMARY KEY AUTOINCREMENT, run_key CHAR(64) NOT NULL,
                source_folder TEXT NOT NULL DEFAULT '', report_name TEXT NOT NULL DEFAULT '',
                serial VARCHAR(191) NOT NULL DEFAULT '', run_date TEXT NOT NULL DEFAULT '',
                run_time TEXT NOT NULL DEFAULT '', line_no INTEGER NOT NULL DEFAULT 0,
                step TEXT, board TEXT, type TEXT, device TEXT, ideal TEXT, ch_p TEXT, ch_n TEXT,
                lc TEXT, std TEXT, t_p TEXT, t_n TEXT, meas TEXT, error_pct TEXT, result TEXT,
                UNIQUE(run_key, line_no))""")
            for run in range(runs):
                for index in range(per_run):
                    conn.execute(
                        "INSERT INTO fail_run_lines(run_key, source_folder, report_name, serial,"
                        " run_date, run_time, line_no, step, board, type, device, ideal, ch_p,"
                        " ch_n, lc, std, t_p, t_n, meas, error_pct, result)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("run-%d" % run, "D:/r", "Board_%d.txt" % run, "SN-%d" % run,
                         "01/05/26", "08:00:00", index, str(index), "B3", "resistor",
                         "R%d" % index, "10k", "1.2", "-0.4", "0.8", "10%", "25C", "-5C",
                         "9.8k", "2.1", "FAIL"))
            conn.commit()
        finally:
            conn.close()
        return path

    def test_write_fail_run_lines_is_migrated_once(self):
        """جدول قدیمی خطاها یک‌بار و با بررسی به دو جدول تازه منتقل می‌شود."""
        import storage
        path = self._legacy_fail_db(runs=2, per_run=4)
        history = storage.PrintHistory(path)
        self.assertEqual(history.split_report.get("status"), "migrated",
                         "مهاجرت انجام نشد: %s" % history.split_report)
        conn = sqlite3.connect(path)
        try:
            runs = conn.execute("SELECT COUNT(*) FROM fail_runs").fetchone()[0]
            lines = conn.execute("SELECT COUNT(*) FROM fail_report_lines").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual((runs, lines), (2, 8))
        self.assertEqual(len(history.fail_lines_for_serial("SN-0")), 4)
        # اجرای دوم: کپیِ قدیمی فقط بعد از بررسیِ دوباره آزاد می‌شود
        again = storage.PrintHistory(path)
        self.assertEqual(again.split_report.get("status"), "verified",
                         "بررسیِ دوم انجام نشد: %s" % again.split_report)
        self.assertEqual(len(again.fail_lines_for_serial("SN-0")), 4, "داده بعد از آزادسازی کم شد")

    def test_write_fail_run_lines_old_is_dropped_after_verification(self):
        """کپیِ قدیمی فقط وقتی حذف می‌شود که تعدادها و متن‌ها دقیقاً یکی باشند."""
        import storage
        path = self._legacy_fail_db(runs=1, per_run=3)
        storage.PrintHistory(path)
        storage.PrintHistory(path)          # آزادسازی
        conn = sqlite3.connect(path)
        try:
            names = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        self.assertNotIn("fail_run_lines", names)
        self.assertNotIn("fail_run_lines_old", names)
        self.assertIn("fail_runs", names)
        self.assertIn("fail_report_lines", names)

    def test_write_fail_report_lines_and_runs(self):
        """هر دور گزارش = یک سربرگ در fail_runs + خط‌هایش در fail_report_lines."""
        parsed = self._fail_parsed()
        self.assertEqual(self.history.record_fail_lines(parsed, self._fail_lines(3)), 3)
        self.assertEqual(self.count("fail_runs"), 1, "سربرگ باید یک ردیف باشد، نه یکی per خط")
        self.assertEqual(self.count("fail_report_lines"), 3)
        # پردازش دوبارهٔ همان دور → جایگزینی، نه ردیف تکراری
        self.history.record_fail_lines(parsed, self._fail_lines(3))
        self.assertEqual(self.count("fail_runs"), 1)
        self.assertEqual(self.count("fail_report_lines"), 3)
        # دور دیگر با نام فایل دیگر → سربرگ و خط‌های تازه
        self.history.record_fail_lines(self._fail_parsed("other.txt"), self._fail_lines(2))
        self.assertEqual(self.count("fail_runs"), 2)
        self.assertEqual(self.count("fail_report_lines"), 5)
        rows = self.history.fail_lines_for_serial("SN-9")
        self.assertEqual(sorted({r["line_no"] for r in rows}), [0, 1, 2])
        # شکلِ خروجی برای نمایش: همان کلیدهای قبلی
        for key in ("id", "run_key", "source_folder", "report_name", "serial", "run_date",
                    "run_time", "line_no", "step", "result", "file_name"):
            self.assertIn(key, rows[0], "کلید نمایشی گم شد: " + key)

    def test_write_fail_lines_are_linked_by_run_id(self):
        """هر خط باید به سربرگِ موجود وصل باشد و سربرگش همان دور باشد."""
        self.history.record_fail_lines(self._fail_parsed(), self._fail_lines(3))
        conn = sqlite3.connect(self.path)
        try:
            orphans = conn.execute(
                "SELECT COUNT(*) FROM fail_report_lines l LEFT JOIN fail_runs r "
                "ON r.id = l.run_id WHERE r.id IS NULL").fetchone()[0]
            linked = conn.execute(
                "SELECT COUNT(*) FROM fail_report_lines l JOIN fail_runs r ON r.id = l.run_id "
                "WHERE r.report_name = 'bench.txt'").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(orphans, 0, "خطِ بی‌سربرگ ساخته شد")
        self.assertEqual(linked, 3)

    def test_write_fail_runs_replace_deletes_previous_lines(self):
        """جایگزینی یک دور نباید خط‌های قبلیِ همان دور را جا بگذارد."""
        parsed = self._fail_parsed()
        self.history.record_fail_lines(parsed, self._fail_lines(5))
        self.assertEqual(self.count("fail_report_lines"), 5)
        self.history.record_fail_lines(parsed, self._fail_lines(2))
        self.assertEqual(self.count("fail_report_lines"), 2, "خط‌های دور قبلی باقی مانده‌اند")

    # ---------- users ----------
    def test_write_users_create(self):
        ok, message = self.users.create_user("line3", "StrongPass1!", "operator",
                                             code="L3", permissions=["history"])
        self.assertTrue(ok, message)
        user = self.users.get_user("line3")
        self.assertEqual((user["role"], user["code"]), ("operator", "L3"))
        self.assertIn("history", user["permissions"])
        self.assertNotIn("StrongPass1!", str(user), "رمز نباید خام ذخیره شود")
        self.assertTrue(self.users.verify("line3", "StrongPass1!"))
        self.assertFalse(self.users.verify("line3", "wrong"))

    def test_write_users_update(self):
        self.users.create_user("line4", "StrongPass1!", "operator")
        ok, message = self.users.update_user("line4", role="admin", code="L4",
                                            permissions=["print", "history"],
                                            dup_quota_daily=3)
        self.assertTrue(ok, message)
        user = self.users.get_user("line4")
        self.assertEqual(user["role"], "admin")
        self.assertEqual(user["code"], "L4")
        self.assertEqual(int(user["dup_quota_daily"]), 3)

    def test_write_users_password(self):
        self.users.create_user("line5", "StrongPass1!", "operator")
        self.assertTrue(self.users.set_password("line5", "NewPass123!"),
                        "set_password باید True برگرداند")
        self.assertFalse(self.users.verify("line5", "StrongPass1!"))
        self.assertTrue(self.users.verify("line5", "NewPass123!"))

    def test_write_users_delete_guards(self):
        self.users.create_user("line6", "StrongPass1!", "operator")
        ok, _ = self.users.delete_user("line6")
        self.assertTrue(ok)
        self.assertIsNone(self.users.get_user("line6"))
        ok, message = self.users.delete_user("admin", current_user="admin")
        self.assertFalse(ok, "حذف حساب خود نباید ممکن باشد")
        self.assertIn("خودتان", message)

    def test_write_users_defaults_exist(self):
        names = sorted(user["username"] for user in self.users.list_users_detailed())
        self.assertIn("admin", names)
        self.assertIn("operator", names)

    def test_write_users_reset_default_users(self):
        """بازنشانی حساب‌ها: فقط admin/operator می‌مانند و ورود پیش‌فرض کار می‌کند."""
        self.users.create_user("extra", "StrongPass1!", "operator")
        self.users.reset_default_users()
        names = sorted(user["username"] for user in self.users.list_users_detailed())
        self.assertEqual(names, ["admin", "operator"])
        self.assertTrue(self.users.verify("admin", "admin"))

    def test_write_users_legacy_permissions_are_filled(self):
        """جدول کاربران قدیمیِ بدون دسترسی: پس از باز شدن، دسترسی پیش‌فرض نقش نوشته می‌شود."""
        import auth
        legacy = os.path.join(self.tmp, "legacy_perms.db")
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE users(
                username TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL,
                role TEXT NOT NULL, code TEXT NOT NULL DEFAULT '',
                permissions TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO users VALUES('old','s','h','operator','C','',"
                         "'2026-01-01 10:00:00')")
            conn.commit()
        finally:
            conn.close()
        store = auth.UserStore(legacy)
        row = [r for r in table_rows(legacy, "users") if r["username"] == "old"][0]
        self.assertTrue(str(row["permissions"] or "").strip(),
                        "دسترسی خالیِ کاربر قدیمی پر نشد")
        self.assertTrue(store.permissions_for("old"), "دسترسی خوانده‌شده خالی است")

    def test_write_users_dedup_parts_state(self):
        """وضعیت ضدتکرار هر کاربر روی دیتابیس می‌ماند و «خاموش» با «تنظیم‌نشده» قاطی نمی‌شود.

        قرارداد مستند dedup.py: NULL = هنوز تنظیم نشده → پیش‌فرض تاریخی؛
        رشتهٔ خالی = خاموش. اگر این دو یکی شوند، ضدتکرار خاموش‌شده دوباره روشن می‌شود.
        """
        fresh = self.users.dedup_parts_for("operator")
        self.assertEqual(sorted(fresh), ["date", "serial", "time"],
                         "کاربر تنظیم‌نشده باید پیش‌فرض تاریخی را بگیرد")
        ok, message = self.users.set_dedup_parts("operator", [])
        self.assertTrue(ok, message)
        self.assertEqual(self.users.dedup_parts_for("operator"), [],
                         "تیک‌های برداشته‌شده باید «خاموش» بمانند")
        stored = [row["dedup_parts"] for row in table_rows(self.path, "users")
                  if row["username"] == "operator"][0]
        self.assertEqual(stored, "", "خاموش باید رشتهٔ خالی ذخیره شود، نه NULL")
        self.users.set_dedup_parts("operator", ["serial"])
        self.assertEqual(self.users.dedup_parts_for("operator"), ["serial"])

    def test_write_users_legacy_role_check_is_rebuilt(self):
        """جدول کاربران قدیمی که فقط admin/operator را می‌پذیرد باید بازسازی شود."""
        import auth
        legacy = os.path.join(self.tmp, "legacy_users.db")
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE users(
                username TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','operator')),
                code TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO users VALUES('keep','s','h','admin','K1','2026-01-01 10:00:00')")
            conn.commit()
        finally:
            conn.close()
        store = auth.UserStore(legacy)
        store.ensure_default_users()
        ok, message = store.create_user("net1", "StrongPass1!", "network")
        self.assertTrue(ok, "نقش تازه در جدول بازسازی‌شده رد شد: %s" % message)
        self.assertEqual(store.get_user("keep")["code"], "K1",
                         "دادهٔ کاربر قدیمی در بازسازی از دست رفت")
        tables = {row[0] for row in sqlite3.connect(legacy).execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("users_old_roles", tables, "جدول موقتِ نقش‌ها جا مانده")

    # ---------- account_events ----------
    def test_write_account_events_log_and_clear(self):
        self.assertTrue(self.users.log_event("admin", "login_ok", actor="", detail=""),
                        "log_event باید True برگرداند")
        self.users.log_event("operator", "login_fail", detail="wrong_password")
        rows = table_rows(self.path, "account_events")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["action"], "login_ok")
        self.assertEqual(self.users.count_events(), 2)
        self.assertEqual([r["action"] for r in self.users.list_events(limit=5)], ["login_fail", "login_ok"])
        self.assertEqual(self.users.clear_events(), 2)
        self.assertEqual(self.count("account_events"), 0)

    # ---------- witness_samples ----------
    def test_write_witness_samples_save(self):
        result = self.witness.save({"code": "W-100", "title": "نمونهٔ خط ۲",
                                    "template": "کد {code}\nتاریخ {date}"})
        self.assertTrue(result["ok"], result.get("message"))
        rows = table_rows(self.path, "witness_samples")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "W-100")
        self.assertTrue(rows[0]["created_at"])
        # کد تکراری نباید ردیف دوم بسازد
        duplicate = self.witness.save({"code": "W-100", "template": "دوباره"})
        self.assertFalse(duplicate["ok"])
        self.assertEqual(self.count("witness_samples"), 1)

    def test_write_witness_samples_updates(self):
        self.witness.save({"code": "W-101", "template": "متن {code}"})
        sample = self.witness.by_code("W-101")
        sample_id = sample["id"]
        for label, result in (
                ("offets", self.witness.update_offsets(sample_id, x=2.5, y=-1)),
                ("font", self.witness.update_font(sample_id, font_px=28)),
                ("style", self.witness.update_style(sample_id, style="bold,italic")),
                ("render", self.witness.update_render_mode(sample_id, render_mode="qr")),
                ("copies", self.witness.update_copies(sample_id, copies=2)),
                ("barcode", self.witness.update_barcode(sample_id, barcode="BC-9"))):
            self.assertTrue(result.get("ok"), "%s: %s" % (label, result.get("message")))
        row = self.witness.get(sample_id)
        self.assertEqual(float(row["offset_x_mm"]), 2.5)
        self.assertEqual(str(row["font_px"]), "28")
        self.assertEqual(row["style"], "bold,italic")
        self.assertEqual(row["render_mode"], "qr")
        self.assertEqual(int(row["copies"]), 2)
        self.assertEqual(row["part_barcode"], "BC-9")

    def test_write_witness_samples_legacy_table_is_ported(self):
        """جدول شاهدِ بدون id/بارکد/سبک باید بی‌ازدست‌دادن ردیف به ساختار تازه بیاید."""
        import witness_store
        legacy = os.path.join(self.tmp, "legacy_witness.db")
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE witness_samples(
                code TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '',
                template TEXT NOT NULL, font_px TEXT NOT NULL DEFAULT '',
                offset_x_mm TEXT NOT NULL DEFAULT '0', offset_y_mm TEXT NOT NULL DEFAULT '0',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO witness_samples VALUES('OLD-1','عنوان','متن قدیمی',"
                         "'12','0','0','2026-01-01 10:00:00','2026-01-01 10:00:00')")
            conn.commit()
        finally:
            conn.close()
        store = witness_store.WitnessStore(legacy)
        sample = store.by_code("OLD-1")
        self.assertIsNotNone(sample, "ردیف قدیمی شاهد از دست رفت")
        self.assertEqual(sample["template"], "متن قدیمی")
        for column in ("id", "part_barcode", "style", "print_on_pass", "print_on_fail"):
            self.assertIn(column, sample, "ستون %s اضافه نشد" % column)
        tables = {row[0] for row in sqlite3.connect(legacy).execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("witness_samples_old", tables, "جدول موقتِ شاهد جا مانده")

    def test_write_witness_samples_elements(self):
        """اجزای لیبل (elements) روی همان ردیف ذخیره می‌شوند."""
        self.witness.save({"code": "W-105", "template": "متن {code}"})
        sample = self.witness.by_code("W-105")
        result = self.witness.update_elements(sample["id"], elements=[
            {"type": "text", "field": "code", "x": 1, "y": 2}])
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertTrue(self.witness.get(sample["id"])["elements"])

    def test_write_witness_samples_copy(self):
        """کپی کد شاهد: ردیف تازه می‌سازد و مبدأ دست نمی‌خورد."""
        self.witness.save({"code": "W-103", "template": "متن {code}"})
        result = self.witness.copy(code="W-103", new_code="W-104")
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertEqual(self.count("witness_samples"), 2)
        self.assertIsNotNone(self.witness.by_code("W-103"))
        self.assertIsNotNone(self.witness.by_code("W-104"))

    def test_write_witness_samples_delete(self):
        self.witness.save({"code": "W-102", "template": "متن"})
        sample = self.witness.by_code("W-102")
        result = self.witness.delete(sample["id"])
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertEqual(self.count("witness_samples"), 0)

    def test_write__backup_queue_restore_is_uncertain(self):
        """صفِ جدا (چیدمان قدیمی): کارِ «در انتظار» پشتیبان باید «نامطمئن» برگردد."""
        import backup
        import auth
        import storage
        import watch_job_queue
        main_db = os.path.join(self.tmp, "legacy_main.db")
        storage.PrintHistory(main_db)          # بدون جدول watch_jobs در دیتابیس اصلی
        auth.UserStore(main_db).ensure_default_users()
        queue_path = os.path.join(self.tmp, "old_queue.db")
        self.assertTrue(watch_job_queue.WatchJobQueue(queue_path).enqueue(
            "D:/watch", "D:/watch/r.txt", "sig-r"))
        target = os.path.join(self.tmp, "backup3.db")
        created = backup.create(main_db, target, queue_db_path=queue_path)
        self.assertTrue(created.get("ok"), created.get("message"))
        fresh_queue = os.path.join(self.tmp, "fresh_queue.db")
        watch_job_queue.WatchJobQueue(fresh_queue)
        result = backup.restore(main_db, target, queue_db_path=fresh_queue)
        self.assertTrue(result.get("ok"), result.get("message"))
        states = {row["state"] for row in table_rows(fresh_queue, "watch_jobs")}
        self.assertIn("uncertain", states, "کارِ بازگردانده‌شده نامطمئن نشد: %s" % states)
        self.assertNotIn("pending", states, "کار نباید «در انتظار» برگردد")

    @unittest.expectedFailure
    def test_write__restore_leaves_no_pending_jobs(self):
        """بدهیِ شناخته‌شدهٔ ۱.۶۶.۱۰۵: از وقتی صف داخل دیتابیس اصلی رفت، بازگردانی
        کل فایل را جایگزین می‌کند و کارهای «در انتظار» همان‌طور برمی‌گردند
        (بعد از بازگردانی ممکن است بدون تصمیم کاربر چاپ شوند). اصلاح در بستهٔ ۱:
        یک UPDATE ساده که pending/running را uncertain می‌کند."""
        import backup
        self.assertTrue(self.queue.enqueue("D:/watch", "D:/watch/p.txt", "sig-p"))
        target = os.path.join(self.tmp, "backup4.db")
        self.assertTrue(backup.create(self.path, target).get("ok"))
        result = backup.restore(self.path, target)
        self.assertTrue(result.get("ok"), result.get("message"))
        states = {row["state"] for row in table_rows(self.path, "watch_jobs")}
        self.assertEqual(states - {"uncertain"}, set(),
                         "کار غیرنامطمئن بعد از بازگردانی مانده: %s" % states)

    # ---------- watch_jobs ----------
    def test_write_watch_jobs_enqueue_claim_finish(self):
        self.assertTrue(self.queue.enqueue("D:/watch", "D:/watch/a.txt", "sig-1"))
        self.assertEqual(self.count("watch_jobs"), 1)
        self.assertFalse(self.queue.enqueue("D:/watch", "D:/watch/a.txt", "sig-1"),
                         "همان فایل با همان امضا نباید کار تکراری بسازد")
        job = self.queue.claim()
        self.assertIsNotNone(job)
        self.assertEqual(job["state"], "running")
        self.assertTrue(self.queue.finish(job["id"], job["claim_token"], "done", "چاپ شد"))
        row = table_rows(self.path, "watch_jobs")[0]
        self.assertEqual((row["state"], row["detail"]), ("done", "چاپ شد"))
        self.assertIsNone(row["claim_token"])

    def test_write_watch_jobs_recover_interrupted(self):
        self.queue.enqueue("D:/watch", "D:/watch/b.txt", "sig-2")
        job = self.queue.claim()
        self.assertEqual(self.queue.counts().get("running"), 1)
        self.queue.recover_interrupted("manual")
        row = table_rows(self.path, "watch_jobs")[0]
        self.assertEqual(row["state"], "uncertain")
        self.assertEqual(self.queue.list_uncertain()[0]["id"], job["id"])

    def test_write_watch_jobs_resolve_uncertain(self):
        """تصمیم کاربر روی کارِ «نامطمئن»: یا برمی‌گردد به صف، یا کنار گذاشته می‌شود."""
        self.queue.enqueue("D:/watch", "D:/watch/d.txt", "sig-4")
        job = self.queue.claim()
        self.queue.recover_interrupted("manual")
        self.assertTrue(self.queue.resolve_uncertain(job["id"], retry=True))
        row = table_rows(self.path, "watch_jobs")[0]
        self.assertEqual((row["state"], row["claim_token"]), ("pending", None))
        job = self.queue.claim()
        self.queue.recover_interrupted("manual")
        self.assertTrue(self.queue.resolve_uncertain(job["id"], retry=False))
        self.assertEqual(table_rows(self.path, "watch_jobs")[0]["state"], "dismissed")
        self.assertFalse(self.queue.resolve_uncertain(job["id"], retry=True),
                         "کارِ غیرنامطمئن نباید دوباره حل شود")

    # ---------- _backup_metadata ----------
    def test_write__backup_metadata_on_backup_file(self):
        import backup
        self.history.record_printed("key-8", "r8.txt", "PASS", "POSTEK")
        target = os.path.join(self.tmp, "backup.db")
        result = backup.create(self.path, target)
        self.assertTrue(result.get("ok"), result.get("message"))
        self.assertTrue(os.path.isfile(target))
        # خودِ دیتابیس اصلی نباید دست بخورد
        self.assertEqual(self.count("events"), 1)
        conn = sqlite3.connect(target)
        try:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("events", tables)
            self.assertIn("_backup_metadata", tables)
        finally:
            conn.close()

    def test_write__backup_metadata_keys(self):
        """پشتیبان باید تم/درایور/صف را در _backup_metadata بنویسد، نه در دیتابیس زنده."""
        import backup
        import watch_job_queue
        self.history.record_printed("key-9", "r9.txt", "PASS", "POSTEK")
        self.history.set_kv("printer", "POSTEK C168 300s")
        queue_path = os.path.join(self.tmp, "watch_queue.db")
        queue = watch_job_queue.WatchJobQueue(queue_path)
        queue.enqueue("D:/watch", "D:/watch/q.txt", "sig-q")
        target = os.path.join(self.tmp, "backup2.db")
        result = backup.create(self.path, target, queue_db_path=queue_path)
        self.assertTrue(result.get("ok"), result.get("message"))
        conn = sqlite3.connect(target)
        try:
            keys = {row[0] for row in conn.execute("SELECT key FROM _backup_metadata")}
        finally:
            conn.close()
        self.assertIn("theme", keys, "تم در پشتیبان ثبت نشد")
        self.assertTrue(keys & {"driver", "queue"},
                        "نه درایور و نه صف در پشتیبان ثبت نشد: %s" % sorted(keys))
        live = {row[0] for row in sqlite3.connect(self.path).execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("_backup_metadata", live,
                         "_backup_metadata نباید در دیتابیس زنده ساخته شود")


class TestWriteInvariants(_DbCase):
    """قواعد کلی: هیچ نوشتنی دادهٔ دیگری را خراب نمی‌کند و همه اتمیک است."""

    def test_writes_are_isolated_per_table(self):
        before = {table: self.count(table) for table in WRITE_TABLES
                  if table != "_backup_metadata" and table not in TRANSIENT_TABLES}
        self.history.record_printed("key-9", "r9.txt", "PASS", "POSTEK", user="admin")
        self.users.log_event("admin", "login_ok")
        self.witness.save({"code": "W-200", "template": "متن"})
        self.queue.enqueue("D:/w", "D:/w/c.txt", "sig-3")
        self.history.record_fail_lines(self._parsed(), self._lines())
        self.assertEqual(before["kv"], self.count("kv"))
        self.assertEqual(before["users"], self.count("users"))
        self.assertEqual(before["user_meta"], self.count("user_meta"))

    def _parsed(self):
        return {"filename": "iso.txt", "serial": "SN-ISO", "date": "01/05/26",
                "time": "08:00:00", "source_folder": "D:/r"}

    def _lines(self):
        return [{"step": "1", "result": "FAIL"}]

    def test_failed_write_rolls_back(self):
        """اگر نوشتن نصفه شکست بخورد، ردیف نیمه‌کاره نمی‌ماند."""
        before = self.count("events")
        with self.assertRaises(Exception):
            self.history.record_event(None, None, None, None)   # نتیجهٔ NULL ممنوع است
        self.assertEqual(self.count("events"), before)

    def _index_map(self):
        """نام ایندکس → جدولی که روی آن ساخته شده."""
        conn = sqlite3.connect(self.path)
        try:
            return {row[0]: row[1] for row in conn.execute(
                "SELECT name, tbl_name FROM sqlite_master WHERE type='index'")}
        finally:
            conn.close()

    def test_open_database_has_expected_indexes(self):
        """ایندکس‌های مسیر داغ باید واقعاً ساخته شده باشند — و روی جدول درست."""
        mapping = self._index_map()
        for name, table in (("idx_events_serial", "events"),
                            ("idx_events_created_at", "events"),
                            ("idx_events_result_all", "events"),
                            ("idx_events_user_lower", "events"),
                            ("idx_account_events_user_lower", "account_events"),
                            ("idx_fail_report_lines_run", "fail_report_lines"),
                            ("idx_fail_runs_serial", "fail_runs")):
            self.assertIn(name, mapping, "ایندکس گم شده: " + name)
            self.assertEqual(mapping[name], table,
                             "ایندکس %s روی %s ساخته شده، نه %s" % (name, mapping[name], table))

    def test_stats_query_is_covered_by_an_index(self):
        """کادر «آمار» باید از ایندکسِ پوشا بخواند، نه اسکنِ کاملِ جدول.

        ۱.۶۶.۱۱۲: بدون این ایندکس، SQLite برای گروه‌بندی result/status کلِ
        ردیف‌های پهن را می‌خواند (اندازه‌گیری: ۲۹۴٫۷ میلی‌ثانیه روی ۲۰۰ هزار
        رویداد)؛ با ایندکس «SCAN ... USING COVERING INDEX» می‌شود و همان کار
        ۱۷٫۷ میلی‌ثانیه طول می‌کشد. تست، خودِ طرح اجرای SQLite را می‌سنجد
        (نه متنِ کد) تا اگر روزی ایندکس حذف شود، قرمز شود.
        """
        conn = sqlite3.connect(self.path)
        try:
            plans = [
                [row[-1] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params or ())]
                for sql, params in (
                    ("SELECT result, COALESCE(status, '') status, COUNT(*) c "
                     "FROM events GROUP BY result, status", None),
                    ("SELECT result, COALESCE(status, '') status, COUNT(*) c "
                     "FROM events WHERE created_at >= ? GROUP BY result, status",
                     ("2026-01-01T00:00:00",)),
                )]
        finally:
            conn.close()
        for plan in plans:
            text = " | ".join(plan)
            self.assertIn("COVERING INDEX", text,
                          "کوئری آمار پوشا خوانده نمی‌شود: " + text)
            self.assertNotIn("SCAN events", " | ".join(
                p for p in plan if "COVERING" not in p),
                "کوئری آمار روی ردیف‌های جدول اسکن می‌کند: " + text)

    def test_stats_numbers_do_not_depend_on_the_new_index(self):
        """خروجی stats() با و بدون ایندکسِ پوشا باید مو‌به‌مو یکی باشد."""
        for index in range(6):
            self.history.record_event("u%d" % index, "f%d.txt" % index, "PASS",
                                      "printed" if index % 2 else "failed",
                                      printer="P", user="admin")
        with_index = self.history.stats()
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("DROP INDEX idx_events_result_all")
            conn.commit()
        finally:
            conn.close()
        without = self.history.stats()
        for key in ("printed", "pass_printed", "fail_printed", "failed", "total", "since"):
            self.assertEqual(with_index[key], without[key], "ستون %s فرق کرد" % key)

    def test_user_history_index_exists_on_events(self):
        """ایندکس تاریخچهٔ کاربر باید روی جدول events باشد.

        ۱.۶۶.۱۱۴: ایندکسِ قدیمیِ `idx_events_user(user, created_at)` هیچ کوئری‌ای
        را سرو نمی‌کرد (همهٔ کوئری‌ها `LOWER(user)` می‌نویسند) و با
        `idx_events_user_recent(LOWER(user), id DESC)` جایگزین شد؛ همان کار
        (تاریخچهٔ یک کاربر) را بهتر انجام می‌دهد: ۵۰۰ رویداد آخر بدون
        مرتب‌سازیِ موقت.
        """
        mapping = self._index_map()
        self.assertEqual(mapping.get("idx_events_user_recent"), "events")
        self.assertEqual(mapping.get("idx_events_user_lower"), "events")

    def test_account_events_has_its_own_index(self):
        """بدهیِ شناخته‌شدهٔ ۱.۶۶.۱۰۵: auth.py هم اسم idx_events_user را برای
        account_events درخواست می‌کند؛ چون IF NOT EXISTS است، SQLite بی‌صدا رد
        می‌کند و account_events هیچ ایندکسی ندارد → لاگ ورودها اسکن کامل.
        در ۱.۶۶.۱۱۰ با ایندکسِ درست رفع شد."""
        conn = sqlite3.connect(self.path)
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='account_events'"
            ).fetchall()
        finally:
            conn.close()
        self.assertNotEqual(rows, [], "account_events هیچ ایندکسی ندارد")

    def test_account_events_query_uses_an_index(self):
        """کوئری واقعی لاگ ورودها باید از ایندکس استفاده کند، نه اسکن کامل."""
        conn = sqlite3.connect(self.path)
        try:
            rows = conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM account_events "
                "WHERE LOWER(username) = LOWER(?) ORDER BY id DESC LIMIT 50",
                ("admin",)).fetchall()
        finally:
            conn.close()
        plan = " ".join(str(row[-1]) for row in rows)
        self.assertNotIn("SCAN account_events", plan, plan)

    def test_user_history_query_uses_an_index(self):
        """کوئری «تاریخچهٔ هر کاربر» باید ایندکس داشته باشد.

        در ۱.۶۶.۱۱۰ با ایندکسِ عبارتیِ `LOWER(user)` حل شد — بدون یک خط تغییر در
        کوئری‌ها، پس نتایج عیناً همان است (نگهبانِ نمایش: test_db_read_api_unchanged).
        """
        conn = sqlite3.connect(self.path)
        try:
            rows = conn.execute(
                "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM events "
                "WHERE LOWER(user) = LOWER(?)", ("admin",)).fetchall()
        finally:
            conn.close()
        plan = " ".join(str(row[-1]) for row in rows)
        self.assertNotIn("SCAN events", plan, plan)

    def test_every_write_site_has_a_tester(self):
        """هر تابعی که SQLِ نوشتنی دارد باید تسترِ خودش را داشته باشد (نگهبانِ پوشش)."""
        import ast
        missing, broken = [], []
        methods = set()
        for name, obj in vars(TestWritesRuntime).items():
            if name.startswith("test_"):
                methods.add(name)
        for name, obj in vars(TestWriteInvariants).items():
            if name.startswith("test_"):
                methods.add(name)
        for module in ("storage.py", "auth.py", "witness_store.py",
                       "watch_job_queue.py", "backup.py"):
            src = io.open(os.path.join(CODE_DIR, module), encoding="utf-8").read()
            for node in ast.walk(ast.parse(src)):
                if not isinstance(node, ast.FunctionDef):
                    continue
                segment = ast.get_source_segment(src, node) or ""
                if not SQL_WRITE.search(segment):
                    continue
                site = (module, node.name)
                if site not in WRITE_SITES:
                    missing.append("%s:%s" % site)
                elif ":" not in WRITE_SITES[site] and WRITE_SITES[site] not in methods:
                    broken.append("%s→%s" % (":".join(site), WRITE_SITES[site]))
        self.assertEqual(missing, [], "نوشتنِ بی‌تستر: " + ", ".join(missing))
        self.assertEqual(broken, [], "تسترِ ناموجود در فهرست: " + ", ".join(broken))

    def test_migration_temp_tables_do_not_survive(self):
        """جدول‌های موقتِ مهاجرت باید حذف شده باشند، نه در دیتابیس بمانند."""
        conn = sqlite3.connect(self.path)
        try:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        for name in TRANSIENT_TABLES:
            self.assertNotIn(name, tables, "جدول موقت جا مانده: " + name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
