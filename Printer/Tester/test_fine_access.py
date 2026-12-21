# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «ریز کردن حق‌های دسترسی» — پیش‌نمایش/راهنما/درایور جدا از چاپ
# Version: 1.66.54
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از پیاده‌سازی نوشته شدند.

درخواست صاحب پروژه: «بیا حق دستری‌ها را خوردتر کن — الان کاربر می‌تونه بره
توی پیش‌نمایش و پرینت لیبل بکنه؛ کاربر نیازی نیست بتونه اون کار رو انجام بده،
کاربر حتی نیازی نیست راهنما هم بتونه بخونه.»

قرارداد:
- مجوزهای تازه: `preview` (پیش‌نمایش جایگاه) و `guide` (راهنما) و
  `driver_settings` (تنظیمات درایور پرینتر) — از `print`/`settings` جدا می‌شوند.
- پیش‌فرض اپراتور دیگر «چاپ» نیست: فقط history + view_codes.
- مهاجرت یک‌باره: «چاپ» یک‌بار از همهٔ ردیف‌های اپراتورِ موجود برداشته می‌شود
  (علامت در `user_meta` تا تکرار نشود؛ ادمین می‌تواند بعداً دوباره بدهد).
- قفل‌ها: پنجرهٔ پیش‌نمایش ← preview · راهنما ← guide · تب/پنجرهٔ درایور ←
  driver_settings · چاپ تست و «چاپ همین» ← print (سر جایش).
- رابط WebView: تب چاپ data-perm="print"، تب راهنما data-perm="guide"،
  زیرتب درایور data-perm="driver_settings"، دکمه‌های 🎯 data-need="preview".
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
UI_DIR = os.path.abspath(os.path.join(CODE_DIR, "..", "ui"))


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestCatalog(unittest.TestCase):
    """فهرست مجوزها ریزتر شده است."""

    def test_catalog_has_fourteen_keys(self):
        self.assertEqual(len(p.CATALOG), 14)
        self.assertEqual(len(set(p.KEYS)), 14)
        for key, label in p.CATALOG:
            self.assertTrue(key.isascii())
            self.assertTrue(label.strip())

    def test_new_keys_present(self):
        for key in ("preview", "guide", "driver_settings"):
            self.assertIn(key, p.KEYS)

    def test_new_labels(self):
        self.assertEqual(p.label("preview"), "پیش‌نمایش جایگاه")
        self.assertEqual(p.label("guide"), "راهنما")
        self.assertEqual(p.label("driver_settings"), "تنظیمات درایور پرینتر")
        self.assertEqual(p.label("settings"), "تنظیمات برنامه")

    def test_operator_default_is_view_only(self):
        self.assertEqual(p.DEFAULT_OPERATOR, ("history", "view_codes"))
        self.assertNotIn("print", p.DEFAULT_OPERATOR)
        self.assertNotIn("preview", p.DEFAULT_OPERATOR)
        self.assertNotIn("guide", p.DEFAULT_OPERATOR)
        self.assertEqual(p.effective("operator"),
                         frozenset(("history", "view_codes")))


class TestOperatorPrintStrip(unittest.TestCase):
    """مهاجرت یک‌باره: «چاپ» از ردیف‌های اپراتورِ موجود برداشته می‌شود."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_fine_")
        self.db = os.path.join(self.tmp, "t.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _seed(self, username, role, permissions):
        with sqlite3.connect(self.db) as conn:
            conn.execute(auth._users_ddl())
            salt = "ab" * 16
            conn.execute(
                "INSERT INTO users(username, role, salt, hash, permissions, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (username, role, salt, auth._hash("pw", salt), permissions,
                 "2026-01-01"))
            conn.commit()

    def test_legacy_operator_loses_print_on_open(self):
        self._seed("op1", "operator", "print,history,view_codes")
        store = auth.UserStore(self.db)
        self.assertEqual(store.permissions_for("op1"),
                         frozenset(("history", "view_codes")))

    def test_migration_runs_only_once_then_admin_can_regrant(self):
        self._seed("op1", "operator", "print,history,view_codes")
        auth.UserStore(self.db)                      # بار اول: برداشته می‌شود
        store = auth.UserStore(self.db)
        self.assertTrue(store.set_permissions(
            "op1", ["print", "history", "view_codes"])[0])
        again = auth.UserStore(self.db)              # علامت خورده → دوباره نه
        self.assertIn("print", again.permissions_for("op1"))

    def test_other_roles_keep_explicit_print(self):
        self._seed("q1", "quality", "print,history")
        store = auth.UserStore(self.db)
        self.assertEqual(store.permissions_for("q1"),
                         frozenset(("print", "history")))

    def test_marker_row_exists_after_open(self):
        self._seed("op1", "operator", "print,history,view_codes")
        auth.UserStore(self.db)
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT value FROM user_meta WHERE key='operator_print_v146'"
            ).fetchone()
        self.assertIsNotNone(row)


class TestTkGates(unittest.TestCase):
    """قفل‌های پنجره‌های Tk — اسکن منبع."""

    @classmethod
    def setUpClass(cls):
        cls.src = _read(os.path.join(CODE_DIR, "printer_app.py"))

    def _block(self, start_marker, end_marker=None):
        start = self.src.index(start_marker)
        if end_marker:
            end = self.src.index(end_marker, start)
        else:
            end = self.src.find("\n    def ", start + 5)
        return self.src[start:end if end > 0 else len(self.src)]

    def test_preview_window_needs_preview_permission(self):
        body = self._block("def open_position_preview",
                           "def show_driver_settings")
        self.assertIn('if not self.can("preview")', body,
                      "پنجرهٔ پیش‌نمایش باید به مجوز preview وصل شود")

    def test_guide_window_needs_guide_permission(self):
        body = self._block("def open_guide")
        self.assertIn('if not self.can("guide")', body,
                      "راهنما باید مجوز خودش را بخواهد")
        apply_role = self._block("def _apply_role", "def _paper_kwargs")
        self.assertIn("self.btn_guide.config", apply_role)
        self.assertIn('self.can("guide")', apply_role,
                      "دکمهٔ راهنما در _apply_role خاموش/روشن می‌شود")

    def test_driver_window_needs_driver_settings(self):
        body = self._block("def show_driver_settings")
        self.assertIn('if not self.can("driver_settings")', body)

    def test_settings_driver_tab_is_gated(self):
        window = self.src.index("def open_settings")
        idx = self.src.index('nb.add(tab_driver, text=" 🖨 درایور پرینتر ")')
        guard = self.src.rfind('if self.can("driver_settings")', window, idx)
        self.assertTrue(window < guard < idx,
                        "تب درایور در تنظیمات بدون مجوز driver_settings اضافه نمی‌شود")

    def test_position_buttons_follow_preview_permission(self):
        block = self._block("def _apply_role", "def _paper_kwargs")
        start = block.index('if not self.can("preview")')
        segment = block[start:block.index("if not self.can(", start + 5)]
        self.assertIn("btn_pos_pass", segment)
        self.assertIn("btn_pos_fail", segment)

    def test_print_current_still_needs_print(self):
        start = self.src.index("def print_current():")
        end = self.src.index("def close():", start)
        block = self.src[start:end]
        self.assertIn('if not self.can("print")', block,
                      "«چاپ همین» از پیش‌نمایش باید مجوز چاپ بخواهد")
        self.assertIn('btn_print.config(state="disabled")', block,
                      "دکمهٔ «چاپ همین» بدون مجوز چاپ خاموش می‌شود")


class TestDesktopApiGates(unittest.TestCase):
    """قفل‌های پل WebView — اسکن منبع."""

    @classmethod
    def setUpClass(cls):
        cls.src = _read(os.path.join(CODE_DIR, "desktop_api.py"))

    def test_method_permission_mapping(self):
        cases = {
            "position_preview": "preview",
            "position_commit": "preview",
            "position_nudge": "preview",
            "position_print": "print",
            "driver_summary": "driver_settings",
            "driver_action": "driver_settings",
            "print_test": "print",
            "print_test_text": "print",
            "settings_state": "settings",
        }
        for method, permission in cases.items():
            idx = self.src.index(f"def {method}(")
            dec_start = self.src.rfind("@_requires", 0, idx)
            self.assertGreater(dec_start, 0, method)
            decorator = self.src[dec_start:idx]
            self.assertIn(f'@_requires("{permission}")', decorator,
                          f"{method} باید به {permission} وصل شود")
        # position_preview_elements دروازهٔ دستیِ نوع-آگاه دارد:
        # «شاهد» با مجوز witness، بقیهٔ انواع با preview (۱.۶۶.۵۴)
        idx = self.src.index("def position_preview_elements(")
        block = self.src[idx:idx + 900]
        self.assertIn('"witness" not in self._permissions()', block)
        self.assertIn('elif "preview" not in self._permissions()', block)


class TestWebGates(unittest.TestCase):
    """قراردادهای رابط WebView — index.html و app.js."""

    @classmethod
    def setUpClass(cls):
        cls.html = _read(os.path.join(UI_DIR, "index.html"))
        cls.js = _read(os.path.join(UI_DIR, "app.js"))

    def test_tabs_carry_permissions(self):
        self.assertIn('<button class="tab active" data-view="print" data-perm="print"',
                      self.html)
        self.assertIn('data-view="guide" data-perm="guide"', self.html)
        self.assertIn('data-sub="driver" data-perm="driver_settings"', self.html)

    def test_preview_buttons_need_preview(self):
        for button in ("btn-pos-pass", "btn-pos-fail", "btn-wit-preview",
                       "btn-pos-save"):
            block = self.html[self.html.index(f'id="{button}"'):]
            block = block[:block.index(">")]
            self.assertIn('data-need="preview"', block,
                          f"{button} باید به preview وصل باشد")

    def test_apply_permissions_covers_every_data_perm_node(self):
        self.assertIn("document.querySelectorAll('[data-perm]')", self.js,
                      "applyPermissions باید همهٔ گره‌های data-perm را پوشش دهد")

    def test_demo_defaults_match_the_new_policy(self):
        self.assertIn("default_operator_permissions: ['history', 'view_codes']",
                      self.js)
        self.assertIn("operator: ['history', 'view_codes']", self.js)
        self.assertIn("role === 'admin' ? perms : ['history', 'view_codes']",
                      self.js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
