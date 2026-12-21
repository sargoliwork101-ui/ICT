# -*- coding: utf-8 -*-
"""تست پشتیبان‌گیری و بازگردانی (`backup.py`).

پشتیبان = یک کپی سالم از همان دیتابیس SQLite که تنظیمات (kv)، کاربران (users) و
کل تاریخچه (events/printed_ids) را با هم دارد. تست‌ها با دیتابیس‌های موقت و
ماژول‌های واقعی `auth`/`storage` کار می‌کنند و به هیچ فایل واقعی کاربر دست نمی‌زنند.
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402

import auth             # noqa: E402
import backup           # noqa: E402
import storage          # noqa: E402
import theme            # noqa: E402

CODE_DIR = helpers.CODE_DIR


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_backup_")
        self.db = os.path.join(self.tmp, "ict.db")
        self.theme_patch = mock.patch.object(theme, "settings_path", return_value=os.path.join(self.tmp, "theme.json"))
        self.theme_patch.start()
        self.old_theme_cache = theme._current_name_cache
        theme._current_name_cache = None
        self.users = auth.UserStore(self.db)
        self.history = storage.PrintHistory(self.db)
        self.history.set_kv("folder", "C:/reports")
        self.history.set_kv("printer", "HP-1020")
        self.users.create_user("ali", "pass1234", "operator", code="77",
                               permissions=["print", "folder"])
        self.history.record_printed("u1", "a.txt", "PASS", "HP-1020")
        self.history.record_event("u2", "b.txt", "FAIL", "failed", "HP-1020", "paper")

    def tearDown(self):
        theme._current_name_cache = self.old_theme_cache
        self.theme_patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _backup_path(self, name="b.db"):
        return os.path.join(self.tmp, name)

    # ------------------------------------------------------------ ساخت
    def test_backup_restores_theme_without_changing_live_database(self):
        path = self._backup_path()
        theme_path = os.path.join(self.tmp, 'theme.json')
        with mock.patch.object(theme, 'settings_path', return_value=theme_path):
            old_cache = theme._current_name_cache
            try:
                theme.set_theme('teal')
                self.assertTrue(backup.create(self.db, path)['ok'])
                with sqlite3.connect(self.db) as conn:
                    self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='_backup_metadata'").fetchone())
                theme.set_theme('analyzer')
                self.assertTrue(backup.restore(self.db, path)['ok'])
                self.assertEqual(theme.current_name(), 'teal')
                self.assertEqual(theme.load_saved_name(), 'teal')
            finally:
                theme._current_name_cache = old_cache

    def test_automatic_and_safety_backups_also_include_theme(self):
        with mock.patch.object(theme, 'settings_path', return_value=os.path.join(self.tmp, 'theme.json')):
            old_cache = theme._current_name_cache
            try:
                theme.set_theme('teal')
                auto = backup.ensure_daily_backup(self.db, backup_dir=os.path.join(self.tmp, 'auto'))
                safe = backup.safety_copy(self.db)
                self.assertEqual(backup._backup_theme(auto), 'teal')
                self.assertEqual(backup._backup_theme(safe), 'teal')
            finally:
                theme._current_name_cache = old_cache

    def test_restore_theme_error_is_not_hidden(self):
        path = self._backup_path()
        self.assertTrue(backup.create(self.db, path)['ok'])
        with mock.patch.object(theme, 'set_theme', side_effect=OSError('read only')):
            result = backup.restore(self.db, path)
        self.assertTrue(result['ok'])
        self.assertIn('تم', result['message'])
        self.assertTrue(result['theme_warning'])
        self.assertTrue(os.path.isfile(result['safety_path']))

    def test_old_backup_without_theme_keeps_current_theme(self):
        path = self._backup_path()
        backup._copy_via_backup(self.db, path)
        with mock.patch.object(theme, 'settings_path', return_value=os.path.join(self.tmp, 'theme.json')):
            old_cache = theme._current_name_cache
            try:
                theme.set_theme('teal')
                self.assertTrue(backup.restore(self.db, path)['ok'])
                self.assertEqual(theme.current_name(), 'teal')
            finally:
                theme._current_name_cache = old_cache

    def test_create_backup(self):
        result = backup.create(self.db, self._backup_path())
        self.assertTrue(result["ok"], result["message"])
        self.assertTrue(os.path.isfile(result["path"]))
        self.assertEqual(result["users"], 3)       # admin + operator + ali
        self.assertEqual(result["history"], 2)
        self.assertEqual(result["settings"], 2)

    def test_backup_contains_everything(self):
        path = self._backup_path()
        self.assertTrue(backup.create(self.db, path)["ok"])
        copy_users = auth.UserStore.__new__(auth.UserStore)   # فقط مسیر را عوض می‌کنیم
        copy_users.__dict__.update(self.users.__dict__)
        copy_users.db_path = path
        self.assertEqual(copy_users.code_for("ali"), "77")
        self.assertEqual(copy_users.permissions_for("ali"), frozenset({"print", "folder"}))
        conn = sqlite3.connect(path)
        try:
            folder = conn.execute("SELECT value FROM kv WHERE key='folder'").fetchone()[0]
            events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(folder, "C:/reports")
        self.assertEqual(events, 2)

    def test_failed_backup_preserves_existing_destination(self):
        path = self._backup_path()
        with open(path, 'wb') as fh:
            fh.write(b'previous backup')
        with mock.patch.object(backup, '_snapshot_theme', side_effect=OSError('disk full')):
            result = backup.create(self.db, path)
        self.assertFalse(result['ok'])
        with open(path, 'rb') as fh:
            self.assertEqual(fh.read(), b'previous backup')

    def test_backup_overwrites_existing_file(self):
        path = self._backup_path()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("old junk")
        self.assertTrue(backup.create(self.db, path)["ok"])
        self.assertTrue(backup.inspect(path)["ok"])

    def test_backup_name_and_description(self):
        self.assertTrue(backup.default_name().endswith(".db"))
        self.assertIn("ict_printer_backup_", backup.default_name())
        result = backup.create(self.db, self._backup_path())
        summary = backup.describe(result)
        self.assertIn("کاربر", summary)
        self.assertIn("تاریخچه", summary)

    def test_create_requires_db(self):
        result = backup.create(os.path.join(self.tmp, "nope.db"), self._backup_path())
        self.assertFalse(result["ok"])
        self.assertIn("پیدا نشد", result["message"])

    def test_cannot_backup_over_itself(self):
        result = backup.create(self.db, self.db)
        self.assertFalse(result["ok"])

    # ------------------------------------------------------------ بررسی فایل
    def test_inspect_valid(self):
        path = self._backup_path()
        backup.create(self.db, path)
        info = backup.inspect(path)
        self.assertTrue(info["ok"])
        self.assertEqual(info["users"], 3)
        self.assertGreater(info["size"], 0)

    def test_inspect_text_file(self):
        path = self._backup_path("notes.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("سلام، من پشتیبان نیستم")
        self.assertFalse(backup.inspect(path)["ok"])

    def test_inspect_foreign_database(self):
        path = self._backup_path("other.db")
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t(x)")
        conn.commit()
        conn.close()
        info = backup.inspect(path)
        self.assertFalse(info["ok"])
        self.assertIn("ICT Printer", info["message"])

    def test_inspect_missing_file(self):
        self.assertFalse(backup.inspect(os.path.join(self.tmp, "none.db"))["ok"])

    # ------------------------------------------------------------ بازگردانی
    def test_restore_brings_values_back(self):
        path = self._backup_path()
        backup.create(self.db, path)
        self.history.set_kv("folder", "D:/changed")
        self.history.set_kv("printer", "OTHER")
        self.users.set_permissions("ali", ["settings"])

        result = backup.restore(self.db, path)
        self.assertTrue(result["ok"], result["message"])

        fresh_history = storage.PrintHistory(self.db)
        fresh_users = auth.UserStore(self.db)
        self.assertEqual(fresh_history.get_kv("folder", ""), "C:/reports")
        self.assertEqual(fresh_history.get_kv("printer", ""), "HP-1020")
        self.assertEqual(fresh_users.permissions_for("ali"), frozenset({"print", "folder"}))
        self.assertEqual(fresh_history.stats()["printed"], 1)

    def test_restore_keeps_duplicate_approval_data(self):
        """۱.۶۶.۴۱ (درخواست صاحب پروژه): «بک‌آپ/ریستور آپدیت هست؟» — سهمیهٔ
        کاربر، شمارندهٔ روزانه، لاگِ تصمیم‌ها و شرط‌های ضدتکرار باید بعد از
        بازگردانی سر جای خود باشند."""
        ok, message = self.users.update_user("ali", dup_quota_daily=5)
        self.assertTrue(ok, message)
        self.history.set_kv("dup_used_ali", "2026-12-13:2")
        self.users.log_event("ali", "dup_printed", actor="ali",
                             detail="چاپ شد — با تأیید سرپرست · دلیل · a.txt")
        self.users.log_event("ali", "dup_declined", actor="ali",
                             detail="a.txt — بدون تأیید رد شد")
        self.history.record_printed(
            "g:name:a.txt", "a.txt", "PASS", "HP-1020",
            detail="با تأیید سرپرست «ali» — دلیل")
        path = self._backup_path()
        self.assertTrue(backup.create(self.db, path)["ok"])

        # بعد از بک‌آپ همه‌چیز عوض می‌شود ← ریستور باید برگرداند
        self.history.set_kv("dup_used_ali", "2026-12-13:9")
        self.history.record_printed("g:name:zzz.txt", "zzz.txt", "PASS", "HP-1020")
        result = backup.restore(self.db, path)
        self.assertTrue(result["ok"], result["message"])

        fresh_history = storage.PrintHistory(self.db)
        fresh_users = auth.UserStore(self.db)
        self.assertEqual(fresh_users.get_user("ali")["dup_quota_daily"], 5)
        self.assertEqual(fresh_history.get_kv("dup_used_ali", ""), "2026-12-13:2")
        self.assertTrue(fresh_history.is_duplicate("g:name:a.txt"))
        self.assertFalse(fresh_history.is_duplicate("g:name:zzz.txt"))
        conn = sqlite3.connect(self.db)
        try:
            actions = [r[0] for r in conn.execute(
                "SELECT action FROM account_events WHERE username='ali' "
                "ORDER BY id")]
            detail = conn.execute(
                "SELECT detail FROM events WHERE unique_id='g:name:a.txt'"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(actions, ["dup_printed", "dup_declined"])
        self.assertIn("با تأیید سرپرست", detail)

    def test_restore_keeps_trace_fields(self):
        self.history.record_printed('trace', 'file.txt', 'PASS', 'P', user='ali', serial='SN',
                                    test_date='01/05/26', test_time='07:28:25', test_status='PASS',
                                    confirmer='boss', approval_reason='damaged')
        path = self._backup_path()
        self.assertTrue(backup.create(self.db, path)['ok'])
        self.history.clear_history()
        self.assertTrue(backup.restore(self.db, path)['ok'])
        row = storage.PrintHistory(self.db).history_for_serial('SN')[0]
        self.assertEqual([row[k] for k in ('test_date', 'test_time', 'test_status', 'confirmer', 'approval_reason')],
                         ['01/05/26', '07:28:25', 'PASS', 'boss', 'damaged'])

    def test_restore_makes_safety_copy(self):
        path = self._backup_path()
        backup.create(self.db, path)
        self.history.set_kv("folder", "D:/after-backup")
        result = backup.restore(self.db, path)
        self.assertTrue(result["ok"])
        safety = result["safety_path"]
        self.assertTrue(safety and os.path.isfile(safety))
        info = backup.inspect(safety)
        self.assertTrue(info["ok"])
        conn = sqlite3.connect(safety)
        try:
            value = conn.execute("SELECT value FROM kv WHERE key='folder'").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(value, "D:/after-backup")   # وضعیت قبل از بازگردانی

    def test_restore_removes_stale_wal_files(self):
        path = self._backup_path()
        backup.create(self.db, path)
        result = backup.restore(self.db, path)
        self.assertTrue(result["ok"], result["message"])
        self.assertFalse(os.path.exists(self.db + "-wal"))
        self.assertEqual(storage.PrintHistory(self.db).get_kv("folder", ""), "C:/reports")

    def test_restore_rejects_bad_file(self):
        bad = self._backup_path("bad.db")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("not a database")
        result = backup.restore(self.db, bad)
        self.assertFalse(result["ok"])
        self.assertIn("بازگردانی انجام نشد", result["message"])
        # دیتابیس فعلی دست‌نخورده مانده
        self.assertEqual(storage.PrintHistory(self.db).get_kv("folder", ""), "C:/reports")

    def test_restore_same_file_is_noop(self):
        result = backup.restore(self.db, self.db)
        self.assertFalse(result["ok"])
        self.assertIn("همین دیتابیس", result["message"])

    def test_restore_older_db_without_permissions_column(self):
        """پشتیبان قدیمی (قبل از ۱.۳۰.۱) هم باید بازگردانی شود؛ Migration خودش مجوز می‌دهد."""
        legacy = self._backup_path("legacy.db")
        salt = "cd" * 16
        conn = sqlite3.connect(legacy)
        conn.executescript("""
            CREATE TABLE users(username TEXT PRIMARY KEY, role TEXT NOT NULL,
                               salt TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE printed_ids(unique_id TEXT PRIMARY KEY, printed_at TEXT NOT NULL,
                                     printer TEXT, status TEXT, filename TEXT);
            CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, unique_id TEXT,
                                filename TEXT, status TEXT, result TEXT NOT NULL,
                                printer TEXT, detail TEXT, created_at TEXT NOT NULL);
        """)
        conn.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                     ("old", "operator", salt, auth._hash("pw123456", salt), "2026-01-01"))
        conn.execute("INSERT INTO kv VALUES('folder','E:/old')")
        conn.commit()
        conn.close()

        result = backup.restore(self.db, legacy)
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(storage.PrintHistory(self.db).get_kv("folder", ""), "E:/old")
        restored_users = auth.UserStore(self.db)
        self.assertEqual(restored_users.verify("old", "pw123456"), "operator")
        # ۱.۶۶.۵۴: بازگردانی نسخهٔ قدیمی هم مشمول مهاجرت «اپراتور بدون چاپ» می‌شود
        self.assertEqual(restored_users.permissions_for("old"),
                         frozenset(("history", "view_codes")))


class DriverQueueBackupTest(unittest.TestCase):
    """۱.۶۶.۵۰ — تنظیمات درایور ویندوز و صف پایش در چرخهٔ پشتیبان (مورد۲).

    قرارداد:
    - تنظیمات درایور (DEVMODE) **داخل خودِ فایل پشتیبان** ذخیره می‌شوند و هنگام
      بازگردانی، بهترین‌تلاش روی همان پرینتر اعمال می‌شوند؛ شکست/نبودِ پرینتر
      هرگز بازگردانی دیتابیس را خراب نمی‌کند و صریح گزارش می‌شود.
    - صف پایش هم ذخیره می‌شود، اما کارهای ناتمام (pending/running) هنگام
      بازگردانی **هرگز** به «در انتظار» برنمی‌گردند ← بدون تصمیم کاربر چاپ
      خودکار نمی‌شود (خطر چاپ تکراری بررسی شده است).
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_driver_bk_")
        self.db = os.path.join(self.tmp, "ict.db")
        self.theme_patch = mock.patch.object(
            theme, "settings_path", return_value=os.path.join(self.tmp, "theme.json"))
        self.theme_patch.start()
        self.old_theme_cache = theme._current_name_cache
        theme._current_name_cache = None
        import auth
        self.users = auth.UserStore(self.db)      # جدول users را می‌سازد (شرط inspect)
        self.history = storage.PrintHistory(self.db)
        self.history.set_kv("folder", "C:/reports")
        self.history.set_kv("printer", "HP-1020")
        self.history.set_kv("paper_w_mm", "40")
        self.history.set_kv("paper_h_mm", "30")

    def tearDown(self):
        theme._current_name_cache = self.old_theme_cache
        self.theme_patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _backup_path(self, name="b.db"):
        return os.path.join(self.tmp, name)

    @staticmethod
    def _fake_printing(printers=None, apply_error=None):
        """ماژول چاپ جعلی — رفتار درایور ویندوز را قابل‌تنظیم می‌کند."""
        mod = mock.Mock()
        mod.list_windows_printers.return_value = (
            ["HP-1020"] if printers is None else list(printers))
        mod.get_devmode_summary.return_value = [
            ("فرم پیش‌فرض", "MyForm"), ("عرض کاغذ", "400 (40.0 میلی‌متر)")]
        mod.detect_paper_mm.return_value = (40.0, 30.0)
        if apply_error is not None:
            mod.set_custom_paper_size.side_effect = apply_error
        else:
            mod.set_custom_paper_size.return_value = 8
        return mod

    # ------------------------------------------------------------ درایور
    def test_backup_captures_driver_settings_inside_the_file(self):
        mod = self._fake_printing()
        result = backup.create(self.db, self._backup_path(), printer_module=mod)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["driver"]["printer"], "HP-1020")
        with sqlite3.connect(self._backup_path()) as conn:
            row = conn.execute(
                "SELECT value FROM _backup_metadata WHERE key='driver'").fetchone()
        data = json.loads(row[0])
        self.assertEqual(data["printer"], "HP-1020")
        self.assertEqual(data["paper_w_mm"], "40")          # از kv (تنظیم برنامه)
        self.assertEqual(data["driver_paper"], [40.0, 30.0])  # از DEVMODE لحظهٔ بک‌آپ
        self.assertTrue(data["driver_rows"])
        # زندهٔ دیتابیس دست نمی‌خورد (مثل تم)
        with sqlite3.connect(self.db) as conn:
            self.assertIsNone(conn.execute(
                "SELECT name FROM sqlite_master WHERE name='_backup_metadata'").fetchone())

    def test_backup_without_printer_has_no_driver_snapshot(self):
        self.history.set_kv("printer", "")
        result = backup.create(self.db, self._backup_path(),
                               printer_module=self._fake_printing())
        self.assertTrue(result["ok"])
        self.assertNotIn("driver", result)

    def test_restore_applies_saved_paper_size_to_the_driver(self):
        self.assertTrue(backup.create(self.db, self._backup_path(),
                                      printer_module=self._fake_printing())["ok"])
        # کاربر بعداً تنظیمات را عوض می‌کند؛ بازگردانی باید همان قبلی را برگرداند
        self.history.set_kv("paper_w_mm", "60")
        self.history.set_kv("paper_h_mm", "50")
        mod = self._fake_printing()
        result = backup.restore(self.db, self._backup_path(), printer_module=mod)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["driver"]["status"], "applied")
        mod.set_custom_paper_size.assert_called_once_with("HP-1020", 40.0, 30.0)
        self.assertIn("درایور", result["message"])
        self.assertEqual(self.history.get_kv("paper_w_mm"), "40")

    def test_restore_reports_missing_printer_without_failing(self):
        self.assertTrue(backup.create(self.db, self._backup_path(),
                                      printer_module=self._fake_printing())["ok"])
        mod = self._fake_printing(printers=[])      # پرینتر روی این سیستم نیست
        result = backup.restore(self.db, self._backup_path(), printer_module=mod)
        self.assertTrue(result["ok"], "نبودِ پرینتر نباید بازگردانی را بشکند")
        self.assertEqual(result["driver"]["status"], "skipped")
        self.assertIn("HP-1020", result["driver"]["message"])
        mod.set_custom_paper_size.assert_not_called()

    def test_restore_reports_driver_refusal_transparently(self):
        self.assertTrue(backup.create(self.db, self._backup_path(),
                                      printer_module=self._fake_printing())["ok"])
        mod = self._fake_printing(
            apply_error=RuntimeError("درایور اجازهٔ تنظیم اندازه را نداد"))
        result = backup.restore(self.db, self._backup_path(), printer_module=mod)
        self.assertTrue(result["ok"], "خطای درایور نباید بازگردانی را بشکند")
        self.assertEqual(result["driver"]["status"], "failed")
        self.assertIn("اجازه", result["driver"]["message"])
        self.assertIn("درایور", result["message"])

    def test_old_backup_without_driver_metadata_restores_normally(self):
        old = self._backup_path("old.db")
        backup._copy_via_backup(self.db, old)          # بدون هیچ metadata
        result = backup.restore(self.db, old,
                                printer_module=self._fake_printing())
        self.assertTrue(result["ok"])
        self.assertEqual(result["driver"]["status"], "absent")
        self.assertNotIn("درایور", result["message"])

    # ------------------------------------------------------------ صف پایش
    def _make_queue(self, name="watch_queue.db"):
        import watch_job_queue
        path = os.path.join(self.tmp, name)
        return path, watch_job_queue.WatchJobQueue(path)

    def test_backup_includes_queue_and_restore_never_autoruns_jobs(self):
        qpath, queue = self._make_queue()
        root = "C:/reports"
        queue.enqueue(root, root + "/a.txt", "10:100")
        queue.enqueue(root, root + "/b.txt", "20:200")
        queue.enqueue(root, root + "/c.txt", "30:300")
        running = queue.claim()                  # a ← running
        done_job = queue.claim()                 # b ← running
        self.assertTrue(queue.finish(done_job["id"], done_job["claim_token"],
                                     "done", "ok"))
        self.assertEqual(running["path"], root + "/a.txt")

        result = backup.create(self.db, self._backup_path(), printer_module=None)
        self.assertTrue(result["ok"])
        self.assertEqual(result["queue"]["jobs"], 3)

        # «قبل از بازگردانی»: صف فعلی کاملاً پاک می‌شود (مثلاً سیستم عوض شده)
        os.remove(qpath)
        restored = backup.restore(self.db, self._backup_path())
        self.assertTrue(restored["ok"], restored.get("message"))
        counts = queue.counts()
        # کلید قانون: هیچ کار ناتمامی «در انتظار/در حال اجرا» نمی‌شود ← چاپ
        # خودکارِ بدون تصمیم کاربر وجود ندارد
        self.assertEqual(counts["pending"], 0, counts)
        self.assertEqual(counts["running"], 0, counts)
        self.assertEqual(counts["uncertain"], 2, counts)   # a (running) + c (pending)
        self.assertEqual(counts["done"], 1, counts)        # تاریچهٔ انجام‌شده حفظ می‌شود
        self.assertEqual(restored["queue"]["uncertain"], 2)
        self.assertIn("نامطمئن", restored["message"])

    def test_restore_keeps_newer_current_queue_rows(self):
        qpath, queue = self._make_queue()
        root = "C:/reports"
        # پشتیبانِ قدیمی با همین امضا (در فایل پشتیبان pending است → نامطمئن می‌شود)
        old_qpath = os.path.join(self.tmp, "old_queue.db")
        import watch_job_queue
        watch_job_queue.WatchJobQueue(old_qpath).enqueue(
            root, root + "/same.txt", "5:5")
        backup.create(self.db, self._backup_path(),
                      queue_db_path=old_qpath)
        # صف فعلی همین کار را «در انتظار» دارد (تازه‌تر از پشتیبان است)
        queue.enqueue(root, root + "/same.txt", "5:5")
        backup.restore(self.db, self._backup_path(), queue_db_path=qpath)
        counts = queue.counts()
        self.assertEqual(counts["pending"], 1, "کارِ تازه‌ترِ فعلی نباید بازنویسی شود")
        self.assertEqual(counts["uncertain"], 0)

    def test_restore_without_queue_backup_leaves_queue_untouched(self):
        qpath, queue = self._make_queue()
        queue.enqueue("C:/reports", "C:/reports/keep.txt", "7:7")
        old = self._backup_path("noqueue.db")
        backup._copy_via_backup(self.db, old)
        result = backup.restore(self.db, old)
        self.assertTrue(result["ok"])
        self.assertEqual(result["queue"]["status"], "absent")
        self.assertEqual(queue.counts()["pending"], 1)

    def test_inspect_reports_driver_and_queue(self):
        _qpath, queue = self._make_queue()
        queue.enqueue("C:/reports", "C:/reports/x.txt", "1:1")
        backup.create(self.db, self._backup_path(),
                      printer_module=self._fake_printing())
        report = backup.inspect(self._backup_path())
        self.assertTrue(report["ok"])
        self.assertEqual(report["driver"], "HP-1020")
        self.assertEqual(report["queue_jobs"], 1)

    # ------------------------------------------------------------ همهٔ تنظیمات
    def test_every_setting_roundtrips_through_backup(self):
        import witness_bridge
        settings = {
            "folder": "D:/line1/reports", "printer": "POSTEK-C168",
            "pass_template": "OK {date}", "fail_template": "NG {time}",
            "paper_w_mm": "40", "paper_h_mm": "30",
            "print_font_px": "34", "test_print_text": "متن آزمایشی",
            "preview_canvas_w_mm": "70", "preview_canvas_h_mm": "60",
            "offset_pass_x_mm": "1.5", "offset_pass_y_mm": "-2",
            "offset_fail_x_mm": "0.5", "offset_fail_y_mm": "3",
            "pass_font_px": "30", "fail_font_px": "28",
            "pass_style": "bold", "fail_style": "italic",
            "pass_render_mode": "elements", "fail_render_mode": "text",
            "watch_method": "inline", "watch_recovery": "manual",
            "watch_recursive": "1", "watch_event_limit": "25",
            "datetime_mode": "file", "ui_zoom": "110", "preview_zoom": "90",
            "auto_backup_enabled": "0", "auto_backup_interval_hours": "6",
            "witness_enabled": "1", "default_template_pass": "P {serial}",
            "default_template_fail": "F {serial}",
            "cond_keys_migrated": "1", "stats_period_days": "7",
        }
        for key, value in settings.items():
            self.history.set_kv(key, value)
        self.assertTrue(backup.create(self.db, self._backup_path())["ok"])

        # همه چیز عوض می‌شود (دیتابیس زنده دستکاری می‌شود)
        for key in settings:
            self.history.set_kv(key, "CHANGED-" + key)
        self.history.set_period_days(30)
        witness_bridge.set_enabled(self.history, False)

        result = backup.restore(self.db, self._backup_path())
        self.assertTrue(result["ok"], result.get("message"))
        for key, value in settings.items():
            self.assertEqual(self.history.get_kv(key), value, key)
        self.assertEqual(self.history.period_days(), 7)
        self.assertTrue(witness_bridge.is_enabled(self.history))
        self.assertEqual(result["settings"], len(settings))


class BackupWiringTest(unittest.TestCase):
    """قراردادهای رابط: تب تنظیمات، فقط ادمین، و پیش‌نمایش مرورگری."""

    def setUp(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            self.app_src = fh.read()
        with open(os.path.join(CODE_DIR, "backup.py"), encoding="utf-8") as fh:
            self.backup_src = fh.read()

    def test_settings_has_backup_tab(self):
        self.assertIn('nb.add(tab_backup, text=" 💾 پشتیبان و بازگردانی ")', self.app_src)
        self.assertIn("def do_backup()", self.app_src)
        self.assertIn("def do_restore()", self.app_src)

    def test_backup_is_admin_only(self):
        self.assertIn("is_admin = self.is_admin", self.app_src)
        self.assertIn('widget.config(state="disabled")', self.app_src)
        self.assertIn("فقط با حساب ادمین", self.app_src)

    def test_restore_closes_app_without_saving(self):
        block = self.app_src[self.app_src.index("def do_restore():"):]
        block = block[:block.index("row_backup = tk.Frame")]
        self.assertIn("self.stop_watch()", block)
        self.assertIn("self._closing = True", block)
        self.assertIn("self.root.destroy()", block)
        self.assertIn("backup.restore(", block)
        # نباید _save_settings صدا زده شود (وگرنه روی نسخهٔ بازگردانده‌شده می‌نویسد)
        self.assertNotIn("_save_settings", block)

    def test_uses_sqlite_backup_api(self):
        self.assertIn(".backup(", self.backup_src)
        self.assertNotIn("shutil.copy", self.backup_src)

    def test_preview_has_backup_routes(self):
        with open(os.path.join(CODE_DIR, os.pardir, "Preview", "preview_server.py"),
                  encoding="utf-8") as fh:
            server = fh.read()
        self.assertIn('if path == "/api/backup"', server)
        self.assertIn('if path == "/api/restore"', server)
        self.assertIn("import backup", server)


if __name__ == "__main__":
    unittest.main(verbosity=2)
