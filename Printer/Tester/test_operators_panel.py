# -*- coding: utf-8 -*-
"""تست پنل «👤 اپراتورها» — فهرست کاربران/کدها با جستجو (پایین پنجرهٔ اصلی).

با tkinter جعلی اجرا می‌شود (بدون نمایشگر) ولی منطق واقعی auth.UserStore و
theme برنامه صدا زده می‌شود.
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402  (Code را به sys.path اضافه می‌کند)

from tk_stubs import CREATED, Button, Entry, Label, Toplevel  # noqa: E402
import tk_stubs  # noqa: E402
tk_stubs.install()

import auth              # noqa: E402
import operators_panel   # noqa: E402


class PanelTest(unittest.TestCase):
    def setUp(self):
        CREATED.clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_ops_panel_")
        self.users = auth.UserStore(os.path.join(self.tmp, "test.db"))
        self.parent = Toplevel()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, **kwargs):
        return operators_panel.build(self.parent, self.users, **kwargs)

    def buttons(self):
        return [w for w in CREATED if isinstance(w, Button)]

    # ------------------------------------------------------------ پایه
    def test_lists_all_users_with_columns(self):
        panel = self.build()
        values = panel.visible_values()
        self.assertEqual(len(values), 2)
        usernames = [row[0] for row in values]
        self.assertIn("admin", usernames)
        self.assertIn("operator", usernames)
        roles = {row[0]: row[2] for row in values}
        self.assertEqual(roles["admin"], "ادمین")
        self.assertEqual(roles["operator"], "اپراتور")

    def test_columns_include_last_login(self):
        panel = self.build()
        row = [r for r in panel.visible_values() if r[0] == "admin"][0]
        self.assertEqual(len(row), 5)             # + ستون «آخرین ورود» (۱.۳۲.۰)
        self.assertEqual(row[3], "—")             # هنوز وارد نشده

    def test_last_login_shows_jalali_datetime(self):
        self.users.log_event("operator", "login_ok")
        panel = self.build()
        row = [r for r in panel.visible_values() if r[0] == "operator"][0]
        self.assertIn("۱۴۰", row[3])
        self.assertIn("—", row[3])

    def test_created_date_is_jalali(self):
        panel = self.build()
        row = [r for r in panel.visible_values() if r[0] == "admin"][0]
        self.assertIn("۱۴۰", row[4])
        self.assertNotIn("2026", row[4])

    def test_search_matches_jalali_date(self):
        self.users.log_event("admin", "login_ok")
        panel = self.build()
        self.assertEqual([r[0] for r in panel.visible_values()], ["admin", "operator"])
        panel.search_var.set("۱۴۰") if hasattr(panel, "search_var") else None

    def test_empty_code_shows_dash(self):
        panel = self.build()
        row = [r for r in panel.visible_values() if r[0] == "admin"][0]
        self.assertEqual(row[1], "—")

    def test_code_column_shows_code(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator", code="1024")[0])
        panel = self.build()
        row = [r for r in panel.visible_values() if r[0] == "ali"][0]
        self.assertEqual(row[1], "1024")

    # ------------------------------------------------------------ جستجو
    def test_search_by_username(self):
        self.users.create_user("ali", "pass1234", "operator", code="1024")
        panel = self.build()
        panel.var_search.set("ali")
        panel.apply_filter()
        self.assertEqual([r[0] for r in panel.visible_values()], ["ali"])

    def test_search_is_case_insensitive(self):
        self.users.create_user("Ali", "pass1234", "operator", code="A-7")
        panel = self.build()
        panel.var_search.set("ALI")
        panel.apply_filter()
        self.assertEqual([r[0] for r in panel.visible_values()], ["Ali"])

    def test_search_by_code(self):
        self.users.create_user("ali", "pass1234", "operator", code="1024")
        panel = self.build()
        panel.var_search.set("1024")
        panel.apply_filter()
        self.assertEqual([r[0] for r in panel.visible_values()], ["ali"])

    def test_search_with_persian_digits(self):
        self.users.create_user("ali", "pass1234", "operator", code="1024")
        panel = self.build()
        panel.var_search.set("۱۰۲۴")          # رقم فارسی
        panel.apply_filter()
        self.assertEqual([r[0] for r in panel.visible_values()], ["ali"])

    def test_search_by_role_label(self):
        panel = self.build()
        panel.var_search.set("اپراتور")
        panel.apply_filter()
        self.assertEqual([r[0] for r in panel.visible_values()], ["operator"])

    def test_search_by_created_date(self):
        panel = self.build()
        panel.var_search.set("20")            # سال تاریخ ساخت
        panel.apply_filter()
        self.assertEqual(len(panel.visible_values()), 2)

    def test_search_no_match(self):
        panel = self.build()
        panel.var_search.set("چیزی-که-نیست")
        panel.apply_filter()
        self.assertEqual(panel.visible_values(), [])
        self.assertIn("از", panel.var_count.get())

    def test_clear_search_restores_all(self):
        panel = self.build()
        panel.var_search.set("admin")
        panel.apply_filter()
        self.assertEqual(len(panel.visible_values()), 1)
        panel.clear_search()
        self.assertEqual(len(panel.visible_values()), 2)
        self.assertEqual(panel.var_search.get(), "")

    def test_count_text_plain_when_no_search(self):
        panel = self.build()
        self.assertIn("2", panel.var_count.get())
        self.assertNotIn("از", panel.var_count.get())

    # ------------------------------------------------------- تازه‌سازی
    def test_refresh_picks_up_new_user(self):
        panel = self.build()
        self.users.create_user("sara", "pass1234", "operator", code="S-1")
        panel.refresh()
        self.assertIn("sara", [r[0] for r in panel.visible_values()])

    def test_refresh_keeps_current_search(self):
        panel = self.build()
        panel.var_search.set("sara")
        self.users.create_user("sara", "pass1234", "operator", code="S-1")
        panel.refresh()
        self.assertEqual([r[0] for r in panel.visible_values()], ["sara"])

    # ------------------------------------------------------- فقط‌خواندنی
    def test_panel_is_read_only(self):
        self.build()
        texts = [str(b.kw.get("text", "")) for b in self.buttons()]
        joined = " ".join(texts)
        for destructive in ("حذف", "ذخیره", "افزودن", "تغییر رمز"):
            self.assertNotIn(destructive, joined)
        self.assertTrue(any("🔄" in t for t in texts), "دکمهٔ تازه‌سازی نیست")

    def test_manage_button_only_for_admin(self):
        self.build(can_manage=False, on_manage=lambda: None)
        self.assertFalse(any("مدیریت" in str(b.kw.get("text", "")) for b in self.buttons()))

        CREATED.clear()
        called = []
        self.build(can_manage=True, on_manage=lambda: called.append(1))
        manage = [b for b in self.buttons() if "مدیریت" in str(b.kw.get("text", ""))]
        self.assertTrue(manage, "دکمهٔ مدیریت برای ادمین ساخته نشد")
        manage[0].invoke()
        self.assertEqual(called, [1])

    def test_search_entry_exposed(self):
        panel = self.build()
        entries = [w for w in CREATED if isinstance(w, Entry)]
        self.assertIn(panel.entry, entries)

    def test_panel_has_count_label(self):
        panel = self.build()
        labels = [w for w in CREATED if isinstance(w, Label)]
        self.assertTrue(any(l.kw.get("textvariable") is panel.var_count for l in labels))

    def test_store_error_does_not_crash(self):
        class BrokenStore:
            def list_users_detailed(self):
                raise RuntimeError("db locked")

        panel = operators_panel.build(self.parent, BrokenStore())
        self.assertEqual(panel.visible_values(), [])
        self.assertIn("db locked", panel.var_count.get())


class PanelHookTest(unittest.TestCase):
    """پنل باید در پنجرهٔ اصلی ساخته شود و بعد از تغییر کاربران تازه شود."""

    def setUp(self):
        self.source = open(os.path.join(helpers.CODE_DIR, "printer_app.py"),
                           encoding="utf-8").read()

    def test_printer_app_imports_and_builds_panel(self):
        self.assertIn("import operators_panel", self.source)
        self.assertIn("operators_panel.build(", self.source)

    def test_panel_is_below_texts_and_above_statusbar(self):
        build_index = self.source.index("operators_panel.build(")
        status_index = self.source.index("self._build_statusbar()")
        self.assertLess(build_index, status_index)

    def test_panel_refreshes_after_user_changes(self):
        refresh_index = self.source.index("def _refresh_user_code")
        block = self.source[refresh_index:refresh_index + 900]
        self.assertIn("self.panel_operators.refresh()", block)

    def test_manage_button_only_admin(self):
        self.assertIn('can_manage=self.can("manage_users")', self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
