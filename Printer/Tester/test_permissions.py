# -*- coding: utf-8 -*-
"""تست «سطح دسترسی» — فهرست مجوزها، پیش‌فرض نقش‌ها، ذخیره‌سازی و اتصال به برنامه.

منطق در `permissions.py` است (بدون tkinter) و ذخیره‌سازی در `auth.py`.
اتصال‌های رابط (قفل دکمه‌ها و پنجرهٔ کاربران) به‌صورت قراردادی بررسی می‌شوند.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402  (Code را به sys.path اضافه می‌کند)

import auth              # noqa: E402
import permissions as p  # noqa: E402

CODE_DIR = helpers.CODE_DIR


class TestCatalog(unittest.TestCase):
    def test_catalog_shape(self):
        self.assertEqual(len(p.CATALOG), 14)
        self.assertEqual(len(set(p.KEYS)), 14)
        for key, label in p.CATALOG:
            self.assertTrue(key.isascii())
            self.assertTrue(label.strip())

    def test_expected_keys_present(self):
        for key in ("print", "preview", "printer", "folder", "templates", "settings",
                    "driver_settings", "guide", "history", "export_csv",
                    "manage_users", "view_codes", "witness"):
            self.assertIn(key, p.KEYS)

    def test_default_operator_is_subset(self):
        # ۱.۶۶.۵۴: اپراتور فقط می‌بیند؛ چاپ/پیش‌نمایش/راهنما ندارد
        self.assertEqual(p.DEFAULT_OPERATOR, ("history", "view_codes"))
        self.assertNotIn("print", p.DEFAULT_OPERATOR)
        self.assertNotIn("settings", p.DEFAULT_OPERATOR)


class TestHelpers(unittest.TestCase):
    def test_normalize_sorts_and_dedups(self):
        self.assertEqual(p.normalize(["settings", "print", "print"]),
                         ("print", "settings"))

    def test_normalize_drops_unknown(self):
        self.assertEqual(p.normalize(["print", "hack"]), ("print",))

    def test_unknown_reports_bad_keys(self):
        self.assertEqual(p.unknown(["print", "hack"]), ["hack"])

    def test_serialize_parse_roundtrip(self):
        text = p.serialize(["history", "print"])
        self.assertEqual(text, "print,history")
        self.assertEqual(p.parse(text), ("print", "history"))

    def test_parse_handles_semicolon_and_spaces(self):
        self.assertEqual(p.parse(" print ; history "), ("print", "history"))

    def test_summary(self):
        self.assertEqual(p.summary([]), "—")
        self.assertIn("چاپ", p.summary(["print"]))
        long_summary = p.summary(p.KEYS, limit=2)
        self.assertIn("مورد دیگر", long_summary)

    def test_effective_admin_always_all(self):
        self.assertEqual(p.effective("admin"), p.ALL)
        self.assertEqual(p.effective("admin", ""), p.ALL)

    def test_effective_operator(self):
        self.assertEqual(p.effective("operator"), frozenset(p.DEFAULT_OPERATOR))
        self.assertEqual(p.effective("operator", ""), frozenset())
        self.assertEqual(p.effective("operator", "print,settings"),
                         frozenset({"print", "settings"}))
        self.assertEqual(p.effective("operator", ["history"]), frozenset({"history"}))


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_perms_")
        self.db = os.path.join(self.tmp, "test.db")
        self.users = auth.UserStore(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_accounts_get_role_defaults(self):
        self.assertEqual(self.users.permissions_for("admin"), p.ALL)
        self.assertEqual(self.users.permissions_for("operator"),
                         frozenset(p.DEFAULT_OPERATOR))

    def test_detailed_list_has_permissions(self):
        row = {r["username"]: r for r in self.users.list_users_detailed()}["operator"]
        self.assertIn("permissions", row)
        self.assertIn("history", row["permissions"])

    def test_create_with_permissions(self):
        ok, msg = self.users.create_user("ali", "pass1234", "operator", code="1024",
                                         permissions=["print", "folder"])
        self.assertTrue(ok, msg)
        self.assertEqual(self.users.permissions_for("ali"), frozenset({"print", "folder"}))

    def test_create_defaults_to_role_permissions(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator")[0])
        self.assertEqual(self.users.permissions_for("ali"), frozenset(p.DEFAULT_OPERATOR))

    def test_create_rejects_unknown_permission(self):
        ok, msg = self.users.create_user("ali", "pass1234", "operator", permissions=["hack"])
        self.assertFalse(ok)
        self.assertIn("مجوز ناشناخته", msg)
        self.assertIsNone(self.users.get_user("ali"))

    def test_update_permissions(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator")[0])
        ok, msg = self.users.set_permissions("ali", ["settings", "export_csv"])
        self.assertTrue(ok, msg)
        self.assertEqual(self.users.permissions_for("ali"),
                         frozenset({"settings", "export_csv"}))

    def test_remove_all_permissions(self):
        self.assertTrue(self.users.set_permissions("operator", [])[0])
        self.assertEqual(self.users.permissions_for("operator"), frozenset())

    def test_role_change_resets_to_defaults_when_not_given(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator",
                                               permissions=["settings"])[0])
        self.assertTrue(self.users.update_user("ali", role="admin")[0])
        self.assertEqual(self.users.permissions_for("ali"), p.ALL)
        self.assertTrue(self.users.update_user("ali", role="operator")[0])
        self.assertEqual(self.users.permissions_for("ali"), frozenset(p.DEFAULT_OPERATOR))

    def test_permissions_persist_after_reopen(self):
        self.assertTrue(self.users.set_permissions("operator", ["print", "folder"])[0])
        again = auth.UserStore(self.db)
        self.assertEqual(again.permissions_for("operator"), frozenset({"print", "folder"}))

    def test_legacy_db_gets_defaults(self):
        legacy = os.path.join(self.tmp, "legacy.db")
        salt = "ab" * 16
        with sqlite3.connect(legacy) as conn:
            conn.execute("""CREATE TABLE users(username TEXT PRIMARY KEY, role TEXT NOT NULL,
                            salt TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL)""")
            conn.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                         ("old", "operator", salt, auth._hash("pw", salt), "2026-01-01"))
            conn.commit()
        store = auth.UserStore(legacy)
        self.assertEqual(store.verify("old", "pw"), "operator")
        self.assertEqual(store.permissions_for("old"), frozenset(p.DEFAULT_OPERATOR))

    def test_unknown_user_has_no_permissions(self):
        self.assertEqual(self.users.permissions_for("ghost"), frozenset())


class TestAppWiring(unittest.TestCase):
    """اتصال‌ها: هر عمل باید به مجوز خودش وصل باشد، نه به «ادمین بودن»."""

    def setUp(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            self.src = fh.read()

    def test_guards_use_permissions(self):
        expected = {
            "open_users": "manage_users",
            "test_print": "print",
            "open_settings": "settings",
            "show_driver_settings": "driver_settings",
            "choose_folder": "folder",
            "export_csv": "export_csv",
            "show_history": "history",
            "open_position_preview": "preview",
        }
        for method, permission in expected.items():
            start = self.src.index(f"def {method}(")
            # کل تابع (تا «def» بعدی) بررسی می‌شود؛ محدود کردن به چند کاراکتر
            # با بلندشدن docstring/test های بعدی بی‌دلیل می‌شکست (۱.۴۳.۰).
            end = self.src.find("\n    def ", start + 5)
            block = self.src[start:end if end > 0 else len(self.src)]
            self.assertIn(f'self.can("{permission}")', block,
                          f"{method} به مجوز {permission} وصل نیست")

    def test_no_admin_only_guards_left(self):
        # هیچ نگهبان «فقط ادمین» نمانده؛ فقط تعریف is_admin برای سازگاری هست
        self.assertEqual(self.src.count("if not self.is_admin"), 0)
        self.assertEqual(self.src.count("if self.is_admin"), 0)
        self.assertEqual(self.src.count("self.is_admin = role =="), 1)

    def test_disabled_widgets_follow_permissions(self):
        block = self.src[self.src.index("def _apply_role"):]
        block = block[:block.index("def _paper_kwargs")]
        start = block.index('if not self.can("folder")')
        block_folder = block[start:block.index("if not self.can(", start + 5)]
        self.assertIn("btn_open_folder", block_folder)
        self.assertIn("btn_view_log", block_folder)
        for permission in ("folder", "printer", "settings", "print", "preview",
                           "guide", "templates", "export_csv", "history",
                           "manage_users"):
            self.assertIn(f'self.can("{permission}")', block)

    def test_panel_needs_view_codes(self):
        self.assertIn('if self.can("view_codes")', self.src)

    def test_login_passes_permissions(self):
        with open(os.path.join(CODE_DIR, "login.py"), encoding="utf-8") as fh:
            login_src = fh.read()
        self.assertIn("permissions_for(", login_src)
        self.assertIn('"permissions":', login_src)
        self.assertIn('creds.get("permissions")', self.src)

    def test_users_window_has_permission_checkboxes(self):
        with open(os.path.join(CODE_DIR, "users_admin.py"), encoding="utf-8") as fh:
            admin_src = fh.read()
        self.assertIn("perms.CATALOG", admin_src)
        self.assertIn("permissions=_selected_permissions()", admin_src)
        self.assertIn('perm_widgets[key].config(state="disabled"', admin_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
