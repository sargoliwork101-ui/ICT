# -*- coding: utf-8 -*-
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

import auth
from auth import UserStore


class TestUserStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_auth_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = UserStore(self.db)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_users_created(self):
        names = dict(self.users.list_users())
        self.assertEqual(names.get("admin"), "admin")
        self.assertEqual(names.get("operator"), "operator")

    def test_defaults_not_duplicated_on_reopen(self):
        again = UserStore(self.db)
        self.assertEqual(len(again.list_users()), 2)

    def test_verify_correct_and_wrong(self):
        self.assertEqual(self.users.verify("admin", "admin"), "admin")
        self.assertEqual(self.users.verify("operator", "operator"), "operator")
        self.assertIsNone(self.users.verify("admin", "wrong"))
        self.assertIsNone(self.users.verify("nobody", "whatever"))
        self.assertIsNone(self.users.verify("", ""))

    def test_change_password_roundtrip(self):
        self.assertTrue(self.users.set_password("admin", "s3cret!"))
        self.assertIsNone(self.users.verify("admin", "admin"))
        self.assertEqual(self.users.verify("admin", "s3cret!"), "admin")

    def test_verify_debug_reasons(self):
        role, reason = self.users.verify_debug("admin", "admin")
        self.assertEqual((role, reason), ("admin", "ok"))
        role, reason = self.users.verify_debug("Admin", "admin")   # case-insensitive
        self.assertEqual((role, reason), ("admin", "ok"))
        _, reason = self.users.verify_debug("nobody", "x")
        self.assertEqual(reason, "no_such_user")
        _, reason = self.users.verify_debug("admin", "WRONG")
        self.assertEqual(reason, "wrong_password")
        _, reason = self.users.verify_debug("", "")
        self.assertEqual(reason, "empty_fields")

    def test_reset_default_users_restores_access(self):
        # کاربر رمز ادمین را عوض می‌کند؛ بعد با «فراموشی رمز» کارت بازنشانی می‌شود
        self.assertTrue(self.users.set_password("admin", "newpass99"))
        self.assertIsNone(self.users.verify("admin", "admin"))
        self.users.reset_default_users()
        self.assertEqual(self.users.verify("admin", "admin"), "admin")
        self.assertEqual(self.users.verify("operator", "operator"), "operator")

    def test_user_store_public_api_complete(self):
        # محافظ در برابر جابه‌جایی آرایش متدها هنگام ویرایش فایل
        from auth import UserStore as US
        for method in ("ensure_default_users", "verify", "verify_debug",
                       "set_password", "reset_default_users", "list_users"):
            self.assertTrue(callable(getattr(US, method, None)),
                            f"UserStore.{method} پیدا نشد")

    def test_passwords_stored_hashed(self):
        import sqlite3
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT username, salt, hash FROM users").fetchall()
        conn.close()
        for username, salt, hash_ in rows:
            self.assertNotIn("admin", hash_)
            self.assertEqual(len(salt), 32)
            self.assertEqual(len(hash_), 64)


class TestUserCode(unittest.TestCase):
    """کد هر کاربر — همان چیزی که با {user} روی لیبل چاپ می‌شود."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_auth_code_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = UserStore(self.db)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_defaults_have_empty_code(self):
        self.assertEqual(self.users.code_for("admin"), "")
        self.assertEqual(self.users.code_for("operator"), "")

    def test_set_code_and_read_back(self):
        self.assertTrue(self.users.set_code("operator", "1024"))
        self.assertEqual(self.users.code_for("operator"), "1024")
        # بی‌حساسیت به بزرگ/کوچک‌نویسی نام کاربری
        self.assertEqual(self.users.code_for("Operator"), "1024")

    def test_code_is_trimmed(self):
        self.assertTrue(self.users.set_code("operator", "   A-12   "))
        self.assertEqual(self.users.code_for("operator"), "A-12")

    def test_invalid_code_rejected(self):
        self.assertFalse(self.users.set_code("operator", "x" * 40))
        self.assertEqual(self.users.code_for("operator"), "")

    def test_code_survives_reopen(self):
        self.users.set_code("operator", "OP-77")
        again = UserStore(self.db)
        self.assertEqual(again.code_for("operator"), "OP-77")

    def test_detailed_list_has_code_and_no_secrets(self):
        self.users.set_code("operator", "55")
        rows = {row["username"]: row for row in self.users.list_users_detailed()}
        self.assertEqual(rows["operator"]["code"], "55")
        self.assertNotIn("hash", rows["operator"])
        self.assertNotIn("salt", rows["operator"])


class TestUserManagement(unittest.TestCase):
    """مدیریت کاربران توسط ادمین — افزودن، ویرایش، حذف و قواعد محافظتی."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_auth_manage_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = UserStore(self.db)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_user_can_login_with_code(self):
        ok, msg = self.users.create_user("ali", "pass1234", "operator", code="1024")
        self.assertTrue(ok, msg)
        self.assertEqual(self.users.verify("ali", "pass1234"), "operator")
        self.assertEqual(self.users.code_for("ali"), "1024")

    def test_create_user_validation(self):
        ok, msg = self.users.create_user("ab", "pass1234", "operator")
        self.assertFalse(ok)
        self.assertIn("۳ تا ۳۲", msg)
        ok, _ = self.users.create_user("ali reza", "pass1234", "operator")
        self.assertFalse(ok)
        ok, msg = self.users.create_user("ali", "12", "operator")
        self.assertFalse(ok)
        self.assertIn("۴ کاراکتر", msg)
        ok, msg = self.users.create_user("ali", "pass1234", "root")
        self.assertFalse(ok)
        self.assertIn("نقش", msg)

    def test_duplicate_username_rejected_case_insensitive(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator")[0])
        ok, msg = self.users.create_user("Ali", "pass1234", "operator")
        self.assertFalse(ok)
        self.assertIn("وجود دارد", msg)

    def test_update_role_and_code(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator")[0])
        ok, msg = self.users.update_user("ali", role="admin", code="MA-1")
        self.assertTrue(ok, msg)
        user = self.users.get_user("ali")
        self.assertEqual((user["role"], user["code"]), ("admin", "MA-1"))
        self.assertEqual(self.users.verify("ali", "pass1234"), "admin")

    def test_last_admin_cannot_be_demoted(self):
        ok, msg = self.users.update_user("admin", role="operator")
        self.assertFalse(ok)
        self.assertIn("آخرین ادمین", msg)
        self.assertEqual(self.users.verify("admin", "admin"), "admin")

    def test_last_admin_cannot_be_deleted(self):
        ok, msg = self.users.delete_user("admin")
        self.assertFalse(ok)
        self.assertIn("آخرین ادمین", msg)

    def test_cannot_delete_yourself(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "admin")[0])
        ok, msg = self.users.delete_user("ali", current_user="ali")
        self.assertFalse(ok)
        self.assertIn("خودتان", msg)

    def test_delete_user_revokes_access(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator")[0])
        ok, msg = self.users.delete_user("ali")
        self.assertTrue(ok, msg)
        self.assertIsNone(self.users.verify("ali", "pass1234"))
        self.assertIsNone(self.users.get_user("ali"))

    def test_second_admin_allows_demotion(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "admin")[0])
        self.assertTrue(self.users.update_user("admin", role="operator")[0])
        self.assertEqual(self.users.count_admins(), 1)

    def test_validation_helpers(self):
        self.assertIsNone(auth.validate_username("ali_1"))
        self.assertIsNotNone(auth.validate_username(""))
        self.assertIsNotNone(auth.validate_username("a b"))
        self.assertIsNone(auth.validate_code(""))
        self.assertIsNone(auth.validate_code("A-12"))
        self.assertIsNotNone(auth.validate_code("x" * 33))
        self.assertIsNone(auth.validate_password("1234"))
        self.assertIsNotNone(auth.validate_password("1234", "4321"))


class TestLegacyUsersMigration(unittest.TestCase):
    """دیتابیس قدیمی بدون ستون code نباید بشکند."""

    def test_code_column_added(self):
        import sqlite3
        tmp = tempfile.mkdtemp(prefix="ict_auth_legacy_")
        db = os.path.join(tmp, "test.db")
        salt = "ab" * 16
        with sqlite3.connect(db) as conn:
            conn.execute("""CREATE TABLE users(
                username TEXT PRIMARY KEY, role TEXT NOT NULL,
                salt TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                         ("old", "admin", salt, auth._hash("oldpass", salt), "2026-01-01"))
            conn.commit()

        users = UserStore(db)
        self.assertEqual(users.verify("old", "oldpass"), "admin")
        self.assertEqual(users.code_for("old"), "")
        self.assertTrue(users.set_code("old", "OLD-9"))
        self.assertEqual(users.code_for("old"), "OLD-9")


class RememberedUserTest(unittest.TestCase):
    """«آخرین کاربر» برای پیش‌پر کردن صفحهٔ ورود (۱.۳۴.۰) — فقط نام کاربری، هرگز رمز."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_remember_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = auth.UserStore(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_remember_and_read(self):
        self.assertTrue(auth.remember_username(self.db, "admin"))
        self.assertEqual(auth.remembered_username(self.db), "admin")
        self.assertTrue(auth.remember_username(self.db, "operator"))
        self.assertEqual(auth.remembered_username(self.db), "operator")

    def test_nothing_remembered_on_fresh_db(self):
        self.assertEqual(auth.remembered_username(self.db), "")

    def test_falls_back_to_last_successful_login_event(self):
        self.users.log_event("ali", "login_ok")
        self.users.log_event("sara", "login_ok")
        self.users.log_event("sara", "logout")
        self.assertEqual(auth.remembered_username(self.db), "sara")

    def test_invalid_username_is_not_stored(self):
        self.assertFalse(auth.remember_username(self.db, "ab"))   # کوتاه‌تر از حد
        self.assertFalse(auth.remember_username(self.db, ""))
        self.assertEqual(auth.remembered_username(self.db), "")

    def test_missing_database_does_not_crash(self):
        self.assertEqual(auth.remembered_username(os.path.join(self.tmp, "no.db")), "")
        self.assertEqual(auth.remembered_username(""), "")

    def test_only_username_is_stored(self):
        auth.remember_username(self.db, "admin")
        with sqlite3.connect(self.db) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?",
                               (auth.LAST_USER_KEY,)).fetchone()
        self.assertEqual(row[0], "admin")
        self.assertNotIn(":", row[0])          # چیزی شبیه user:pass ذخیره نشده


class RolesAndEventsTest(unittest.TestCase):
    """نقش‌های تازه (تعمیرات/نت/کیفیت) + لاگ ورود (۱.۳۲.۰)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_auth32_")
        self.db = os.path.join(self.tmp, "auth.db")
        self.users = auth.UserStore(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_role_catalog(self):
        self.assertEqual(auth._ROLES,
                         ("admin", "operator", "maintenance", "network", "quality"))
        self.assertEqual(auth.role_label("maintenance"), "تعمیرات")
        self.assertEqual(auth.role_label("network"), "نت")
        self.assertEqual(auth.role_label("quality"), "کیفیت")

    def test_new_role_starts_without_permissions(self):
        ok, message = self.users.create_user("tech1", "pass1234", "maintenance")
        self.assertTrue(ok, message)
        self.assertEqual(self.users.permissions_for("tech1"), frozenset())
        self.assertEqual(self.users.get_user("tech1")["role"], "maintenance")

    def test_all_new_roles_accepted(self):
        for index, role in enumerate(("maintenance", "network", "quality")):
            ok, message = self.users.create_user(f"user{index}", "pass1234", role)
            self.assertTrue(ok, f"{role}: {message}")

    def test_invalid_role_rejected(self):
        ok, message = self.users.create_user("bad1", "pass1234", "manager")
        self.assertFalse(ok)
        self.assertIn("نقش", message)

    def test_old_two_role_check_is_migrated(self):
        """دیتابیس قدیمی CHECK دو‌نقشی دارد و باید خودکار بازسازی شود."""
        legacy = os.path.join(self.tmp, "legacy.db")
        salt = "ef" * 16
        conn = sqlite3.connect(legacy)
        try:
            conn.execute("""CREATE TABLE users(username TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK(role IN ('admin','operator')),
                salt TEXT NOT NULL, hash TEXT NOT NULL, code TEXT NOT NULL DEFAULT '',
                permissions TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                         ("old", "operator", salt, auth._hash("pw123456", salt),
                          "77", "print", "2026-01-01"))
            conn.commit()
        finally:
            conn.close()
        store = auth.UserStore(legacy)
        self.assertEqual(store.verify("old", "pw123456"), "operator")
        self.assertEqual(store.code_for("old"), "77")
        ok, message = store.create_user("net1", "pass1234", "network")
        self.assertTrue(ok, message)
        sql = sqlite3.connect(legacy).execute(
            "SELECT sql FROM sqlite_master WHERE name='users'").fetchone()[0]
        self.assertIn("maintenance", sql)

    def test_log_event_and_list(self):
        self.users.log_event("admin", "login_ok")
        self.users.log_event("admin", "logout")
        self.users.log_event("ghost", "login_fail", detail="رمز اشتباه")
        rows = self.users.list_events()
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["username"], "ghost")      # تازه‌ترین اول
        self.assertEqual(rows[0]["action"], "login_fail")
        self.assertEqual(rows[0]["detail"], "رمز اشتباه")
        self.assertIn("created_at", rows[0])

    def test_log_search_and_filter(self):
        self.users.log_event("admin", "login_ok")
        self.users.log_event("ali", "login_fail")
        self.assertEqual([r["action"] for r in self.users.list_events(search="ali")],
                         ["login_fail"])
        self.assertEqual([r["username"] for r in self.users.list_events(actions=["login_ok"])],
                         ["admin"])
        self.assertEqual(len(self.users.list_events(username="ali")), 1)

    def test_last_login_tracks_only_successful_logins(self):
        self.assertEqual(self.users.last_login("operator"), "")
        self.users.log_event("operator", "login_fail")
        self.assertEqual(self.users.last_login("operator"), "")
        self.users.log_event("operator", "login_ok")
        first = self.users.last_login("operator")
        self.assertTrue(first)
        time.sleep(0.01)
        self.users.log_event("operator", "login_ok")
        self.assertGreaterEqual(self.users.last_login("operator"), first)

    def test_detailed_list_has_last_login(self):
        self.users.log_event("operator", "login_ok")
        row = {r["username"]: r for r in self.users.list_users_detailed()}["operator"]
        self.assertTrue(row["last_login"])
        self.assertEqual({r["username"]: r for r in self.users.list_users_detailed()}["admin"]["last_login"], "")

    def test_action_labels(self):
        self.assertEqual(auth.action_label("login_ok"), "ورود موفق")
        self.assertEqual(auth.action_label("logout"), "خروج")
        self.assertEqual(auth.action_label("user_delete"), "حذف کاربر")
        self.assertEqual(auth.action_label("چیز-ناشناخته"), "چیز-ناشناخته")

    def test_log_never_stores_password(self):
        self.users.log_event("admin", "login_fail", detail="رمز اشتباه")
        rows = self.users.list_events()
        for row in rows:
            self.assertNotIn("pass", str(row).lower())
            self.assertNotIn("hash", str(row).lower())

    def test_dup_declined_is_labeled_and_events_support_unbounded_and_offset(self):
        import sqlite3
        self.assertEqual(auth.action_label("dup_declined"), "انصراف از چاپ تکراری")
        self.assertIn("dup_declined", auth.ACTIONS)
        with sqlite3.connect(self.users.db_path) as conn:
            conn.executemany(
                "INSERT INTO account_events(username, action, actor, detail, created_at) "
                "VALUES(?, ?, ?, ?, ?)",
                [("admin", "login_ok", "", f"row-{i}", f"2026-12-16T08:00:{i % 60:02d}")
                 for i in range(600)])
        self.assertEqual(self.users.count_events(username="admin"), 600)
        self.assertEqual(self.users.action_counts(username="admin")["login_ok"], 600)
        self.assertEqual(len(self.users.list_events(limit=None, username="admin")), 600)
        page1 = self.users.list_events(limit=200, offset=0, username="admin")
        page2 = self.users.list_events(limit=200, offset=200, username="admin")
        self.assertEqual(len(page1), 200)
        self.assertEqual(len(page2), 200)
        self.assertTrue({r["id"] for r in page1}.isdisjoint({r["id"] for r in page2}))


if __name__ == "__main__":
    unittest.main()
