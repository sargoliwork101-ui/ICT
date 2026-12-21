#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تسترِ «آدرس‌دهیِ عددیِ کاربر» — مرحلهٔ ۲ نقشهٔ دیتابیس (۱.۶۶.۱۱۲).

خواستهٔ صاحب پروژه: «جدول با ID وصل باشد» **و** «وابستگی‌ها نباید از بین بره».
این فایل همان دو خواسته را روی کدِ واقعی می‌سنجد (نه با grep):

  ۱) جدول `users` شناسهٔ عددی (`id`) می‌گیرد و **هیچ ردیفی گم نمی‌شود**
     (تعداد + همهٔ ستون‌ها + هش رمز یکی‌یکی مقایسه می‌شوند).
  ۲) تاریخچهٔ چاپ و لاگ حساب هر کدام `user_id` می‌گیرند؛ مقدارش هم در لحظهٔ
     نوشتن و هم برای ردیف‌های قدیمی (مهاجرتِ دسته‌ای/قابل‌ادامه) پر می‌شود.
  ۳) حذف کاربر **هیچ رویدادی را پاک نمی‌کند**؛ فقط آدرسش NULL می‌شود و نمایش
     مثل قبل از روی نامِ متنی ادامه دارد (تریگر `trg_users_unlink`).
  ۴) خروجی‌های خواندن مو‌به‌مو همان قبلی‌اند (ستونِ داخلی نشت نمی‌کند).

اجرا:  python3 Printer/Tester/test_db_user_links.py -v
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

import auth        # noqa: E402
import db          # noqa: E402
import permissions as perms   # noqa: E402
import storage     # noqa: E402

USER_COLUMNS = ("username", "role", "salt", "hash", "code", "permissions",
                "dedup_parts", "dup_quota_daily", "created_at")
EVENT_DISPLAY = ("id", "unique_id", "filename", "status", "result", "printer", "detail",
                 "created_at", "user", "serial", "test_date", "test_time", "test_status",
                 "confirmer", "approval_reason", "print_error", "printed")
ACCOUNT_DISPLAY = ("id", "username", "action", "actor", "detail", "created_at")


def rows(path, sql, params=()):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def columns(path, table):
    return [row["name"] for row in rows(path, "PRAGMA table_info(%s)" % table)]


def build_legacy_users(path, people=2):
    """دیتابیس قدیمی: `users` با کلیدِ متنی (بدون id) و CHECK کاملِ نقش‌ها.

    CHECK کامل است تا مهاجرتِ نقش‌ها (که خودش جدول را بازسازی می‌کند) اجرا نشود
    و تست دقیقاً همان مسیرِ «افزودن شناسهٔ عددی» را بسنجد.
    """
    roles_sql = ", ".join("'%s'" % role for role in perms.ROLES)
    conn = sqlite3.connect(path)
    try:
        conn.execute("""CREATE TABLE users(
            username TEXT PRIMARY KEY,
            role TEXT NOT NULL CHECK(role IN (%s)),
            salt TEXT NOT NULL,
            hash TEXT NOT NULL,
            code TEXT NOT NULL DEFAULT '',
            permissions TEXT NOT NULL DEFAULT '',
            dedup_parts TEXT,
            dup_quota_daily INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL)""" % roles_sql)
        for index in range(people):
            name = "legacy%d" % index
            conn.execute(
                "INSERT INTO users(username, role, salt, hash, code, permissions, "
                "dedup_parts, dup_quota_daily, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (name, "operator", "salt%d" % index, "hash%d" % index, "C%d" % index,
                 perms.serialize(perms.defaults_for("operator")), "serial,date", index,
                 "2025-01-0%dT10:00:00" % (index + 1)))
        conn.commit()
    finally:
        conn.close()


class UserIdBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestUsersTableGetsIntegerId(UserIdBase):
    def test_users_table_gains_integer_id_without_losing_rows(self):
        """قلبِ خواستهٔ «وابستگی‌ها نریزد»: بعد از افزودن شناسه، هر ردیف سالم است."""
        build_legacy_users(self.path, people=3)
        before = rows(self.path, "SELECT * FROM users ORDER BY username")
        auth.UserStore(self.path)
        after = rows(self.path, "SELECT * FROM users ORDER BY username")
        self.assertEqual(len(before), len(after), "تعداد ردیف‌های کاربران عوض شد")
        for old, new in zip(before, after):
            for column in USER_COLUMNS:
                self.assertEqual(old[column], new[column],
                                 "ستون %s در کاربر %s عوض شد" % (column, old["username"]))
            self.assertIsInstance(new["id"], int, "شناسهٔ عددی ساخته نشد")
        ids = [row["id"] for row in after]
        self.assertEqual(ids, sorted(set(ids)), "شناسه‌ها یکتا و صعودی نیستند")

    def test_id_is_the_primary_key_and_username_stays_unique(self):
        auth.UserStore(self.path)
        info = rows(self.path, "PRAGMA table_info(users)")
        primary = [row["name"] for row in info if row["pk"]]
        self.assertEqual(primary, ["id"], "کلید اصلی باید همان id باشد: %s" % primary)
        unique = [row for row in rows(self.path, "PRAGMA index_list(users)")
                  if int(row["unique"] or 0)]
        self.assertNotEqual(unique, [], "یکتاییِ نام کاربری حفظ نشد")
        conn = sqlite3.connect(self.path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO users(username, role, salt, hash, created_at) "
                             "VALUES('admin', 'admin', 's', 'h', '2026-01-01T00:00:00')")
        finally:
            conn.close()

    def test_old_copy_is_kept_then_freed_after_verification(self):
        """الگوی امن: نسخهٔ قبلی تا تأییدِ برابری می‌ماند، بعد آزاد می‌شود."""
        build_legacy_users(self.path, people=2)
        auth.UserStore(self.path)
        kept = rows(self.path, "SELECT name FROM sqlite_master "
                               "WHERE type='table' AND name='users_old_ids'")
        self.assertEqual(len(kept), 1, "نسخهٔ قبلیِ کاربران نگه داشته نشد")
        auth.UserStore(self.path)          # اجرای دوم: برابری بررسی و فضا آزاد می‌شود
        gone = rows(self.path, "SELECT name FROM sqlite_master "
                               "WHERE type='table' AND name='users_old_ids'")
        self.assertEqual(gone, [], "نسخهٔ تکراریِ کاربران آزاد نشد")
        self.assertEqual(len(rows(self.path, "SELECT * FROM users")), 2)

    def test_rebuilding_twice_does_not_duplicate_ids(self):
        auth.UserStore(self.path)
        first = rows(self.path, "SELECT id, username FROM users ORDER BY username")
        auth.UserStore(self.path)
        second = rows(self.path, "SELECT id, username FROM users ORDER BY username")
        self.assertEqual(first, second, "شناسه‌ها در اجرای دوم عوض شدند")

    def test_removed_mismatch_keeps_the_old_copy(self):
        """اگر روزی نسخهٔ قدیمی با جدول فعلی یکی نباشد، پاک نمی‌شود (محافظ)."""
        build_legacy_users(self.path, people=1)
        auth.UserStore(self.path)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("UPDATE users SET hash='changed' WHERE username='legacy0'")
            conn.commit()
        finally:
            conn.close()
        auth.UserStore(self.path)
        kept = rows(self.path, "SELECT name FROM sqlite_master "
                               "WHERE type='table' AND name='users_old_ids'")
        self.assertEqual(len(kept), 1, "نسخهٔ ناهمخوان نباید حذف شود")


class TestUserIdOnWrite(UserIdBase):
    def setUp(self):
        super().setUp()
        self.users = auth.UserStore(self.path)
        self.history = storage.PrintHistory(self.path)

    def test_print_event_gets_the_integer_id_of_its_user(self):
        admin_id = self.users.user_id("admin")
        self.history.record_event("k1", "f.txt", "PASS", "printed", printer="P", user="admin")
        self.history.record_printed("k2", "g.txt", "PASS", "P", user="ADMIN")
        found = rows(self.path, "SELECT user, user_id FROM events ORDER BY id")
        self.assertEqual([row["user"] for row in found], ["admin", "ADMIN"])
        self.assertEqual([row["user_id"] for row in found], [admin_id, admin_id],
                         "آدرسِ عددی روی رویداد نوشته نشد")

    def test_account_event_gets_the_integer_id(self):
        admin_id = self.users.user_id("admin")
        self.users.log_event("admin", "login_ok")
        found = rows(self.path, "SELECT username, user_id FROM account_events")
        self.assertEqual(found, [{"username": "admin", "user_id": admin_id}])

    def test_unknown_or_empty_user_still_writes_a_row(self):
        self.history.record_event("k3", "f.txt", "PASS", "printed", user="ghost")
        self.history.record_event("k4", "f.txt", "FAIL", "failed", user="")
        found = rows(self.path, "SELECT user, user_id FROM events ORDER BY id")
        self.assertEqual(found, [{"user": "ghost", "user_id": None},
                                 {"user": "", "user_id": None}],
                         "نوشتنِ بی‌کاربر نباید بشکند یا آدرسِ غلط بسازد")


class TestBackfill(UserIdBase):
    def test_backfill_links_legacy_rows(self):
        """ردیف‌های قدیمی هم آدرس می‌گیرند؛ نامِ ناشناخته NULL می‌ماند و پاک نمی‌شود."""
        self.users = auth.UserStore(self.path)
        self.history = storage.PrintHistory(self.path)
        conn = sqlite3.connect(self.path)
        try:
            for name, uid in (("admin", "a1"), ("operator", "o1"), ("ghost", "g1")):
                conn.execute("INSERT INTO events(unique_id, filename, status, result, "
                             "printer, detail, created_at, user) VALUES(?,?,?,?,?,?,?,?)",
                             (uid, "f.txt", "PASS", "printed", "P", "", "2026-01-01T10:00:00", name))
            conn.execute("DELETE FROM kv WHERE key IN ('user_links_events_id',"
                         " 'user_links_account_events_id')")
            conn.commit()
        finally:
            conn.close()
        report = auth.relink_user_ids(self.path)
        self.assertEqual(report["status"], "done")
        self.assertEqual(report["events"], 2, "دو ردیفِ شناخته‌شده باید وصل شوند")
        linked = {row["user"]: row["user_id"]
                  for row in rows(self.path, "SELECT user, user_id FROM events")}
        admin_id = self.users.user_id("admin")
        operator_id = self.users.user_id("operator")
        self.assertEqual(linked, {"admin": admin_id, "operator": operator_id, "ghost": None})

    def test_backfill_is_incremental_and_resumable(self):
        self.users = auth.UserStore(self.path)
        self.history = storage.PrintHistory(self.path)
        conn = sqlite3.connect(self.path)
        try:
            for index in range(1200):
                conn.execute("INSERT INTO events(unique_id, filename, status, result, "
                             "printer, detail, created_at, user) VALUES(?,?,?,?,?,?,?,?)",
                             ("b%d" % index, "f.txt", "PASS", "printed", "P", "",
                              "2026-01-01T10:00:00", "admin"))
            conn.commit()
        finally:
            conn.close()
        report = auth.relink_user_ids(self.path, batch=500)
        self.assertEqual(report["events"], 1200, "مهاجرتِ دسته‌ای همه را وصل نکرد")
        marker = rows(self.path, "SELECT value FROM kv WHERE key='user_links_events_id'")
        self.assertEqual(marker, [{"value": "1200"}], "نشانگرِ پیشرفت ذخیره نشد")
        again = auth.relink_user_ids(self.path, batch=500)
        self.assertEqual(again["events"], 0, "اجرای دوم نباید کل جدول را دوباره اسکن کند")
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, "
                         "detail, created_at, user) VALUES(?,?,?,?,?,?,?,?)",
                         ("late", "f.txt", "PASS", "printed", "P", "",
                          "2026-01-02T10:00:00", "operator"))
            conn.commit()
        finally:
            conn.close()
        last = auth.relink_user_ids(self.path)
        self.assertEqual(last["events"], 1, "ردیفِ تازه‌تر از نشانگر باید وصل شود")

    def test_history_without_users_table_does_not_break(self):
        """تاریخچه‌ای که هنوز جدول کاربران ندارد باید بی‌خطا ساخته شود."""
        history = storage.PrintHistory(self.path)
        self.assertEqual(history.user_links["status"], "skipped")
        history.record_event("k9", "f.txt", "PASS", "printed", user="admin")
        self.assertEqual(len(history.history()), 1)

    def test_legacy_events_table_gains_user_id_column(self):
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, "
                         "unique_id TEXT, filename TEXT, status TEXT, result TEXT NOT NULL, "
                         "printer TEXT, detail TEXT, created_at TEXT NOT NULL)")
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, "
                         "detail, created_at) VALUES('old','f.txt','PASS','printed','P','',"
                         "'2025-05-05T10:00:00')")
            conn.commit()
        finally:
            conn.close()
        storage.PrintHistory(self.path)
        self.assertIn("user_id", columns(self.path, "events"))
        self.assertEqual(len(rows(self.path, "SELECT * FROM events")), 1, "ردیف قدیمی گم شد")


class TestDependenciesSurvive(UserIdBase):
    def setUp(self):
        super().setUp()
        self.users = auth.UserStore(self.path)
        self.history = storage.PrintHistory(self.path)
        self.users.create_user("temp1", "temp1pass", "operator")
        for index in range(3):
            self.history.record_event("t%d" % index, "f.txt", "PASS", "printed",
                                      printer="P", user="temp1")
        self.users.log_event("temp1", "login_ok")

    def test_deleting_a_user_keeps_every_history_row(self):
        before = rows(self.path, "SELECT id, unique_id, user FROM events ORDER BY id")
        accounts_before = rows(self.path, "SELECT id, username FROM account_events")
        ok, message = self.users.delete_user("temp1", current_user="admin")
        self.assertTrue(ok, message)
        after = rows(self.path, "SELECT id, unique_id, user, user_id FROM events ORDER BY id")
        self.assertEqual([{k: row[k] for k in ("id", "unique_id", "user")} for row in after],
                         before, "حذفِ کاربر ردیف‌های تاریخچه را دست زد")
        self.assertEqual([row["user_id"] for row in after], [None, None, None],
                         "آدرسِ عددیِ کاربرِ حذف‌شده باید NULL شود")
        accounts_after = rows(self.path, "SELECT id, username, user_id FROM account_events")
        self.assertEqual([{k: row[k] for k in ("id", "username")} for row in accounts_after],
                         accounts_before, "لاگ حساب با حذفِ کاربر پاک شد")
        self.assertTrue(all(row["user_id"] is None for row in accounts_after))

    def test_displayed_columns_do_not_change_after_the_link(self):
        """همان ردیف‌ها، همان ستون‌ها — ستونِ داخلی در خروجی نیست."""
        listed = self.history.history(limit=10)
        self.assertEqual(tuple(listed[0].keys()), EVENT_DISPLAY)
        self.assertNotIn("user_id", listed[0])
        profile = self.history.user_profile("temp1")
        self.assertEqual(tuple(profile["recent"][0].keys()), EVENT_DISPLAY)
        events = self.users.list_events()
        self.assertEqual(tuple(events[0].keys()), ACCOUNT_DISPLAY)
        self.assertEqual(profile["tests"], 3)

    def test_trigger_is_created_and_survives_reopen(self):
        found = rows(self.path, "SELECT name FROM sqlite_master "
                                "WHERE type='trigger' AND name='trg_users_unlink'")
        self.assertEqual(len(found), 1, "تریگرِ نگهبانِ پیوند ساخته نشد")
        storage.PrintHistory(self.path)
        again = rows(self.path, "SELECT name FROM sqlite_master "
                                "WHERE type='trigger' AND name='trg_users_unlink'")
        self.assertEqual(len(again), 1)

    def test_renaming_and_recreating_the_same_username_sees_old_history(self):
        """رفتار قبلی حفظ می‌شود: تاریخچه با نام کاربری دیده می‌شود، نه شناسه."""
        self.users.delete_user("temp1", current_user="admin")
        self.users.create_user("temp1", "newpass123", "operator")
        profile = self.history.user_profile("temp1")
        self.assertEqual(profile["tests"], 3, "تاریخچهٔ همان نام کاربری گم شد")

    def test_reset_default_users_relinks_history(self):
        admin_id = self.users.user_id("admin")
        self.history.record_event("r1", "f.txt", "PASS", "printed", user="admin")
        self.users.reset_default_users()
        new_admin = self.users.user_id("admin")
        self.assertIsNotNone(new_admin, "حسابِ پیش‌فرض ساخته نشد")
        linked = rows(self.path, "SELECT user_id FROM events WHERE unique_id='r1'")
        self.assertEqual(linked, [{"user_id": new_admin}],
                         "بعد از بازنشانی، تاریخچه به شناسهٔ تازه وصل نشد")
        # نکته: چون کلِ جدول کاربران پاک و از نو ساخته می‌شود، SQLite ممکن است
        # همان شماره‌ها را دوباره بدهد؛ چیزی که مهم است این است که پیوندها
        # واقعاً به شناسهٔ فعلیِ همان نام کاربری اشاره کنند (بررسی شد بالا).
        self.assertIsInstance(admin_id, int)
        self.assertEqual(self.history.user_profile("admin")["tests"], 1)

    def test_foreign_keys_are_enabled_on_the_shared_gateway(self):
        conn = db.connect(self.path)
        try:
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone(), (1,),
                             "کلید خارجی روی اتصالِ برنامه روشن نیست")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [],
                             "ردیفِ یتیم در دیتابیس هست")
        finally:
            conn.close()

    def test_user_id_column_is_indexed(self):
        for table in ("events", "account_events"):
            names = {row["name"] for row in rows(
                self.path, "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=?",
                (table,))}
            self.assertIn("idx_%s_user_id" % table, names,
                          "ستونِ فرزند باید ایندکس داشته باشد: " + table)


if __name__ == "__main__":
    unittest.main(verbosity=2)
