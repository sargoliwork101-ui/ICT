#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ داده — «هیچ داده‌ای کم نشود، هیچ ستون/جدولی گم نشود».

خواستهٔ صاحب پروژه (۱.۶۶.۱۰۷): «نمی‌خوام هیچ کدوم از این داده‌هایی که داره ذخیره
می‌شه کم بشه؛ فقط می‌خوام مرتب بشه و درست ذخیره بشه».

این فایل یک دیتابیس «قدیمی» با همهٔ جدول‌های نسل‌های قبل می‌سازد، آن را با کدِ
امروز باز می‌کند (یعنی همهٔ مهاجرت‌ها اجرا می‌شوند) و بعد **ردیف‌به‌ردیف و
ستون‌به‌ستون** بررسی می‌کند که:

۱. هر ردیفِ قبلی هنوز هست و مقدار همهٔ ستون‌های قبلی‌اش **دقیقاً** همان است؛
۲. هیچ جدولی حذف نشده و هیچ ستونی کم نشده (فقط اضافه می‌شود)؛
۳. جدول/ستونِ ناشناخته (که کاربر یا نسخهٔ دیگری اضافه کرده) دست‌نخورده می‌ماند؛
۴. تعداد ردیف هیچ جدولی کم نمی‌شود؛
۵. پشتیبان‌گیری و بازگردانی هم همهٔ ردیف‌ها را برمی‌گردانند؛
۶. `PRAGMA integrity_check` بعد از همهٔ این‌ها ok است.

اجرا:  python3 Printer/Tester/test_db_data_preservation.py -v
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth          # noqa: E402
import backup        # noqa: E402
import storage       # noqa: E402
import watch_job_queue  # noqa: E402
import witness_store    # noqa: E402


# ---------------------------------------------------------------------------
# دیتابیسِ «نسل قبل» — اسکیمای واقعی نسخه‌های قدیمی (بدون ستون‌هایی که بعداً اضافه شدند)
# ---------------------------------------------------------------------------
LEGACY_SQL = [
    """CREATE TABLE printed_ids(
        unique_id TEXT PRIMARY KEY, printed_at TEXT NOT NULL,
        printer TEXT, status TEXT, filename TEXT)""",
    """CREATE TABLE events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, unique_id TEXT, filename TEXT,
        status TEXT, result TEXT NOT NULL, printer TEXT, detail TEXT,
        created_at TEXT NOT NULL)""",
    "CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT)",
    # جدول خام قدیمی که دیگر نوشته نمی‌شود؛ فقط نباید حذف شود
    """CREATE TABLE fail_lines(
        id INTEGER PRIMARY KEY AUTOINCREMENT, serial TEXT,
        line_no INTEGER, text TEXT)""",
    # جدول نسلِ قبلِ خطاها (پیش از شکستن به سربرگ + خط)
    """CREATE TABLE fail_run_lines(
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_key CHAR(64) NOT NULL,
        source_folder TEXT NOT NULL DEFAULT '', report_name TEXT NOT NULL DEFAULT '',
        serial VARCHAR(191) NOT NULL DEFAULT '', run_date TEXT NOT NULL DEFAULT '',
        run_time TEXT NOT NULL DEFAULT '', line_no INTEGER NOT NULL DEFAULT 0,
        step TEXT, board TEXT, type TEXT, device TEXT, ideal TEXT, ch_p TEXT, ch_n TEXT,
        lc TEXT, std TEXT, t_p TEXT, t_n TEXT, meas TEXT, error_pct TEXT, result TEXT,
        UNIQUE(run_key, line_no))""",
    """CREATE TABLE users(
        username TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','operator')),
        code TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""",
    "CREATE TABLE user_meta(key TEXT PRIMARY KEY, value TEXT)",
    """CREATE TABLE account_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, action TEXT,
        actor TEXT, detail TEXT, created_at TEXT NOT NULL)""",
    """CREATE TABLE witness_samples(
        code TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', template TEXT NOT NULL,
        font_px TEXT NOT NULL DEFAULT '', offset_x_mm TEXT NOT NULL DEFAULT '0',
        offset_y_mm TEXT NOT NULL DEFAULT '0',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    # جدولِ ناشناخته — مثل چیزی که کاربر یا نسخهٔ دیگری ساخته است
    "CREATE TABLE my_notes(id INTEGER PRIMARY KEY, note TEXT)",
]

LEGACY_ROWS = [
    ("INSERT INTO printed_ids VALUES(?,?,?,?,?)",
     [("SN-100|01/05/26|08:00:00", "2026-01-01 10:00:00", "POSTEK", "PASS", "Board_1.txt"),
      ("Board_2.txt", "2026-01-01 10:05:00", "POSTEK", "PASS", "Board_2.txt")]),
    ("INSERT INTO events(unique_id,filename,status,result,printer,detail,created_at)"
     " VALUES(?,?,?,?,?,?,?)",
     [("SN-100|01/05/26|08:00:00", "Board_1.txt", "PASS", "printed", "POSTEK", "چاپ PASS",
       "2026-01-01 10:00:00"),
      ("Board_2.txt", "Board_2.txt", "PASS", "printed", "POSTEK", "",
       "2026-01-01 10:05:00"),
      ("SN-300", "Board_3.txt", "FAIL", "failed", "POSTEK", "کاغذ تمام شد",
       "2026-01-02 09:00:00")]),
    ("INSERT INTO kv VALUES(?,?)",
     [("printer", "POSTEK C168 300s"), ("paper_w_mm", "40"), ("paper_h_mm", "30"),
      ("dedup_parts", "serial,date,time"), ("last_login_user", "operator"),
      ("period_days", "7")]),
    ("INSERT INTO fail_lines(serial,line_no,text) VALUES(?,?,?)",
     [("SN-300", 0, "R1 10K 9.8K 2%"), ("SN-300", 1, "R2 4.7K 4.9K 4%")]),
    ("INSERT INTO users VALUES(?,?,?,?,?,?)",
     [("admin", "s1", "h1", "admin", "A1", "2026-01-01 09:00:00"),
      ("operator", "s2", "h2", "operator", "O1", "2026-01-01 09:00:00")]),
    ("INSERT INTO user_meta VALUES(?,?)", [("last_login_user", "operator")]),
    ("INSERT INTO account_events(username,action,actor,detail,created_at) VALUES(?,?,?,?,?)",
     [("admin", "login_ok", "", "", "2026-01-01 09:00:00"),
      ("operator", "login_fail", "", "wrong_password", "2026-01-02 09:30:00")]),
    ("INSERT INTO witness_samples VALUES(?,?,?,?,?,?,?,?)",
     [("W-1", "نمونهٔ خط ۲", "کد {code}\nتاریخ {date}", "12", "0.5", "-0.5",
       "2026-01-01 09:00:00", "2026-01-01 09:00:00"),
      ("W-2", "", "متن سادهٔ شاهد", "", "0", "0",
       "2026-01-02 09:00:00", "2026-01-02 09:00:00")]),
    ("INSERT INTO my_notes(note) VALUES(?)", [("یادداشت کاربر",)]),
    ("INSERT INTO fail_run_lines(run_key, source_folder, report_name, serial, run_date,"
     " run_time, line_no, step, board, type, device, ideal, ch_p, ch_n, lc, std, t_p, t_n,"
     " meas, error_pct, result) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
     [("rk-%d" % run, "D:/legacy", "Board_%d.txt" % run, "SN-%d" % run, "01/05/26",
       "08:00:00", index, str(index), "B3", "resistor", "R%d" % index, "10k", "1.2",
       "-0.4", "0.8", "10%", "25C", "-5C", "9.8k", "2.1", "FAIL")
      for run in range(2) for index in range(3)]),
]


def build_legacy_db(path):
    """دیتابیس قدیمی + کمی داده در هر جدول؛ همچنین یک ستونِ ناشناخته."""
    conn = sqlite3.connect(path)
    try:
        for sql in LEGACY_SQL:
            conn.execute(sql)
        for sql, rows in LEGACY_ROWS:
            conn.executemany(sql, rows)
        # ستونِ ناشناخته روی جدول موجود (نباید گم شود)
        conn.execute("ALTER TABLE events ADD COLUMN my_extra TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE events SET my_extra='نگه‌داری شود'")
        conn.commit()
    finally:
        conn.close()


def tables(path):
    conn = sqlite3.connect(path)
    try:
        return sorted(row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    finally:
        conn.close()


def columns(path, table):
    conn = sqlite3.connect(path)
    try:
        return [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]
    finally:
        conn.close()


def snapshot(path, table):
    """{ستون‌ها: [...], ردیف‌ها: [tuple,...]} — فقط ستون‌های موجود در همین لحظه."""
    conn = sqlite3.connect(path)
    try:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]
        rows = conn.execute("SELECT %s FROM %s" % (", ".join(cols), table)).fetchall()
    finally:
        conn.close()
    return {"columns": cols, "rows": rows}


def take_snapshot(path):
    return {table: snapshot(path, table) for table in tables(path)}


def integrity(path):
    conn = sqlite3.connect(path)
    try:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0]).lower()
    finally:
        conn.close()


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")
        build_legacy_db(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_everything(self):
        """همان کاری که برنامه هنگام بالا آمدن می‌کند."""
        history = storage.PrintHistory(self.path)
        users = auth.UserStore(self.path)
        users.ensure_default_users()
        witness = witness_store.WitnessStore(self.path)
        queue = watch_job_queue.WatchJobQueue(self.path)
        return history, users, witness, queue


class TestLegacyDataSurvives(_Base):
    """دیتابیس قدیمی، بعد از باز شدن با کدِ امروز، هیچ داده‌ای را از دست نمی‌دهد."""

    def test_every_row_and_value_is_kept(self):
        before = take_snapshot(self.path)
        self.open_everything()
        after = take_snapshot(self.path)
        from test_db_api_contract import MOVED_TABLES
        for table, old in before.items():
            if table in MOVED_TABLES:
                continue          # جدولِ مهاجرت‌شده جای دیگری بررسی می‌شود
            self.assertIn(table, after, "جدول حذف شد: " + table)
            new = after[table]
            missing = set(old["columns"]) - set(new["columns"])
            self.assertEqual(missing, set(),
                             "ستون‌های گم‌شده در %s: %s" % (table, sorted(missing)))
            index = [new["columns"].index(name) for name in old["columns"]]
            kept = {tuple(row[i] for i in index) for row in new["rows"]}
            lost = [row for row in old["rows"] if row not in kept]
            self.assertEqual(lost, [],
                             "%d ردیف از %s گم شد یا مقدارش عوض شد؛ نمونه: %s"
                             % (len(lost), table, lost[:2]))

    def test_row_counts_never_decrease(self):
        before = {t: len(snapshot(self.path, t)["rows"]) for t in tables(self.path)}
        self.open_everything()
        after = {t: len(snapshot(self.path, t)["rows"]) for t in tables(self.path)}
        from test_db_api_contract import MOVED_TABLES
        for table, count in before.items():
            if table in MOVED_TABLES:
                continue
            self.assertGreaterEqual(after[table], count,
                                    "تعداد ردیف %s از %d به %d کم شد"
                                    % (table, count, after[table]))

    def test_unknown_table_and_column_survive(self):
        self.open_everything()
        self.assertIn("my_notes", tables(self.path), "جدول ناشناختهٔ کاربر پاک شد")
        self.assertIn("my_extra", columns(self.path, "events"),
                      "ستون ناشناختهٔ events پاک شد")
        conn = sqlite3.connect(self.path)
        try:
            note = conn.execute("SELECT note FROM my_notes").fetchone()[0]
            extra = conn.execute("SELECT my_extra FROM events LIMIT 1").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(note, "یادداشت کاربر")
        self.assertEqual(extra, "نگه‌داری شود")

    def test_app_still_works_after_migration(self):
        """بعد از مهاجرت، نوشتن/خواندن همهٔ قابلیت‌ها کار می‌کند (قابلیت از دست نرود)."""
        history, users, witness, queue = self.open_everything()
        history.record_printed("SN-NEW", "Board_9.txt", "PASS", "POSTEK", user="admin")
        self.assertIn("SN-NEW", [row["unique_id"] for row in history.history(limit=50)])
        # رمزِ قدیمیِ نامعتبر نباید خطا بدهد؛ بعد از تنظیم رمز، ورود باید کار کند
        self.assertFalse(users.verify("admin", "admin"))
        self.assertTrue(users.set_password("admin", "FreshPass1!"))
        self.assertTrue(users.verify("admin", "FreshPass1!"), "ورود بعد از مهاجرت کار نمی‌کند")
        self.assertTrue(users.log_event("admin", "login_ok"))
        self.assertTrue(users.get_user("operator") is not None)
        self.assertTrue(witness.save({"code": "W-NEW", "template": "متن {code}"})["ok"])
        self.assertIsNotNone(witness.by_code("W-1"), "نمونهٔ شاهدِ قدیمی ناپدید شد")
        self.assertTrue(queue.enqueue("D:/w", "D:/w/a.txt", "sig"))
        self.assertEqual(integrity(self.path), "ok")

    def test_integrity_is_ok_after_migrations(self):
        self.open_everything()
        self.assertEqual(integrity(self.path), "ok")

    def test_migrated_fail_rows_carry_every_value(self):
        """بعد از مهاجرت، هر خطِ قدیمی با همهٔ مقدارهایش در جدول‌های تازه هست."""
        before = snapshot(self.path, "fail_run_lines")
        columns = before["columns"]
        old_rows = before["rows"]
        self.assertGreater(len(old_rows), 0)
        self.open_everything()
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            new_rows = [dict(row) for row in conn.execute(
                "SELECT l.id, r.run_key, r.source_folder, r.report_name, r.serial,"
                " r.run_date, r.run_time, l.line_no, l.step, l.board, l.type, l.device,"
                " l.ideal, l.ch_p, l.ch_n, l.lc, l.std, l.t_p, l.t_n, l.meas, l.error_pct,"
                " l.result FROM fail_report_lines l JOIN fail_runs r ON r.id = l.run_id")]
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        self.assertEqual(len(new_rows), len(old_rows), "تعداد خط‌ها بعد از مهاجرت یکی نیست")
        old_set = {tuple(row[columns.index(name)] for name in columns if name != "id")
                   for row in old_rows}
        new_set = {tuple(row[name] for name in columns if name != "id") for row in new_rows}
        self.assertEqual(old_set, new_set, "مقدارهای خط‌ها بعد از مهاجرت عوض شد")
        self.assertNotIn("fail_run_lines", tables, "جدول قدیمی باید مهاجرت کرده باشد")
        self.assertIn("fail_run_lines_old", tables,
                      "کپیِ بررسی‌شده باید یک دور بماند تا در اجرای بعد آزاد شود")
        self.assertIn("fail_runs", tables)
        self.assertIn("fail_report_lines", tables)
        # اجرای بعدی: کپیِ قدیمی فقط بعد از بررسیِ دوباره آزاد می‌شود و داده سالم است
        self.open_everything()
        conn = sqlite3.connect(self.path)
        try:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            count = conn.execute("SELECT COUNT(*) FROM fail_report_lines").fetchone()[0]
        finally:
            conn.close()
        self.assertNotIn("fail_run_lines_old", tables, "کپیِ قدیمی آزاد نشد")
        self.assertEqual(count, len(old_rows), "داده بعد از آزادسازی کم شد")

    def test_moved_columns_really_carry_their_values(self):
        """اگر ساختار مرتب شود و ستونی جابه‌جا شود، **همهٔ مقدارهای قبلی** باید در مقصد باشند.

        الان هیچ جابه‌جایی ثبت نشده (MOVED_COLUMNS خالی)؛ این تست همیشه اجرا می‌شود و
        روزی که جدول‌ها را مرتب کردیم، واقعاً داده را دنبال می‌کند.
        """
        from test_db_api_contract import MOVED_COLUMNS
        before = take_snapshot(self.path)
        self.open_everything()
        after = take_snapshot(self.path)
        for (table, column), (new_table, new_column) in MOVED_COLUMNS.items():
            self.assertIn(table, before)
            self.assertIn(new_table, after)
            old_values = {row[before[table]["columns"].index(column)]
                          for row in before[table]["rows"]}
            old_values = {value for value in old_values if value not in (None, "")}
            new_values = {row[after[new_table]["columns"].index(new_column)]
                          for row in after[new_table]["rows"]}
            missing = old_values - new_values
            self.assertEqual(missing, set(),
                             "%d مقدار از «%s.%s» به مقصد نرسید؛ نمونه: %s"
                             % (len(missing), table, column, list(missing)[:3]))


class TestBackupKeepsEverything(_Base):
    """پشتیبان و بازگردانی هم نباید چیزی کم کنند."""

    def test_backup_contains_every_table_and_row(self):
        self.open_everything()
        before = {t: len(snapshot(self.path, t)["rows"]) for t in tables(self.path)
                  if t != "_backup_metadata"}
        target = os.path.join(self.tmp, "backup.db")
        result = backup.create(self.path, target)
        self.assertTrue(result.get("ok"), result.get("message"))
        for table, count in before.items():
            self.assertIn(table, tables(target), "جدول در پشتیبان نیست: " + table)
            self.assertEqual(len(snapshot(target, table)["rows"]), count,
                             "تعداد ردیف %s در پشتیبان %d است، نه %d"
                             % (table, len(snapshot(target, table)["rows"]), count))
        # خودِ دیتابیس زنده دست‌نخورده
        self.assertEqual({t: len(snapshot(self.path, t)["rows"]) for t in before}, before)

    def test_restore_brings_every_row_back(self):
        self.open_everything()
        target = os.path.join(self.tmp, "backup.db")
        self.assertTrue(backup.create(self.path, target).get("ok"))
        before = {t: len(snapshot(self.path, t)["rows"]) for t in tables(self.path)
                  if t != "_backup_metadata"}
        # داده‌های بعد از پشتیبان را خراب می‌کنیم و بعد بازگردانی می‌کنیم
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM witness_samples")
            conn.commit()
        finally:
            conn.close()
        result = backup.restore(self.path, target)
        self.assertTrue(result.get("ok"), result.get("message"))
        after = {t: len(snapshot(self.path, t)["rows"]) for t in before}
        self.assertEqual(after, before, "بازگردانی همهٔ ردیف‌ها را برنگرداند")
        self.assertEqual(integrity(self.path), "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
