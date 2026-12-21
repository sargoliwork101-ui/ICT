#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ قابلیت‌ها — «هیچ قابلیتی از بین نرود».

خواستهٔ صاحب پروژه (۱.۶۶.۱۰۷): «نمی‌خوام قابلیت هامون از بین بره».

فهرست زیر **عکسِ لحظه‌ایِ نسخهٔ ۱.۶۶.۱۰۷** است: همهٔ توابع و کلاس‌های عمومیِ
لایهٔ دیتابیس، همهٔ متدهای عمومیِ چهار مخزن داده، نام نقش‌ها، بخش‌های ضدتکرار،
و جدول/ستون‌های دیتابیس. هر کدام از این‌ها اگر روزی حذف یا تنگ‌تر شود، این
تست قرمز می‌شود — پیش از اینکه کاربر چیزی را در برنامه گم‌شده ببیند.

افزودن چیزِ تازه آزاد است (فهرست فقط باید بزرگ‌تر شود)؛ فقط حذف/تنگ‌شدن ممنوع است.

اجرا:  python3 Printer/Tester/test_db_api_contract.py -v
"""
import inspect
import os
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth            # noqa: E402
import backup          # noqa: E402
import db              # noqa: E402
import dedup           # noqa: E402
import permissions     # noqa: E402
import storage         # noqa: E402
import watch_job_queue  # noqa: E402
import witness_store    # noqa: E402

MODULES = {"storage": storage, "auth": auth, "witness_store": witness_store,
           "watch_job_queue": watch_job_queue, "backup": backup, "db": db}
CLASSES = {"PrintHistory": storage.PrintHistory, "UserStore": auth.UserStore,
           "WitnessStore": witness_store.WitnessStore,
           "WatchJobQueue": watch_job_queue.WatchJobQueue}

# جدول → ستون‌ها؛ فقط باید بزرگ‌تر شود، هرگز کوچک‌تر
SCHEMA = {
    "printed_ids": ["unique_id", "printed_at", "printer", "status", "filename"],
    "events": ["id", "unique_id", "filename", "status", "result", "printer", "detail",
               "created_at", "user", "serial", "test_date", "test_time", "test_status",
               "confirmer", "approval_reason", "print_error", "printed",
               # ۱.۶۶.۱۱۲ — آدرسِ عددیِ کاربر (افزودنی؛ نمایش دست نمی‌خورد)
               "user_id"],
    "kv": ["key", "value"],
    "fail_runs": ["id", "run_key", "source_folder", "report_name", "serial", "run_date",
                  "run_time", "line_count", "created_at"],
    "fail_report_lines": ["id", "run_id", "line_no", "step", "board", "type", "device",
                          "ideal", "ch_p", "ch_n", "lc", "std", "t_p", "t_n", "meas",
                          "error_pct", "result"],
    "users": ["username", "salt", "hash", "role", "code", "created_at", "permissions",
              "dedup_parts", "dup_quota_daily",
              # ۱.۶۶.۱۱۲ — شناسهٔ عددی (کلید اصلی)
              "id"],
    "user_meta": ["key", "value"],
    "account_events": ["id", "username", "action", "actor", "detail", "created_at",
                       # ۱.۶۶.۱۱۲ — آدرسِ عددیِ کاربر
                       "user_id"],
    "witness_samples": ["id", "code", "title", "template", "font_px", "offset_x_mm",
                        "offset_y_mm", "created_at", "updated_at", "part_barcode", "style",
                        "print_on_pass", "print_on_fail", "elements", "render_mode", "copies"],
    "watch_jobs": ["id", "watch_root", "path", "signature", "state", "claim_token",
                   "detail", "created_at", "updated_at"],
    # ۱.۶۶.۱۱۴ — «جمع روزانه» (کشِ مشتق برای سرعتِ آمار؛ منبعِ داده همان تاریخچه است)
    "stats_daily": ["day", "username", "result", "status", "printer", "total", "user_id"],
    "stats_meta": ["key", "value"],
}

# ---------------------------------------------------------------------------
# جابه‌جاییِ مجازِ ساختار — «جدول‌ها می‌توانند مرتب شوند، داده نه».
# صاحب پروژه (۱.۶۶.۱۰۸): «من نگفتم جدول‌ها همینی که هست بمونه، داده‌ها برام مهمه».
# هر ستونی که از جدولی برداشته می‌شود باید این‌جا ثبت شود و بگوید داده‌اش کجا رفت؛
# تستِ نگهبانی وجودِ مقصد را بررسی می‌کند و تستِ «حفظ داده» می‌سنجد که
# **همهٔ مقدارهای قبلی** در مقصد تازه هستند (نه اینکه فقط جدول ساخته شده).
# قالب: (جدول، ستون) → (جدول تازه، ستون تازه)
# ---------------------------------------------------------------------------
MOVED_COLUMNS = {}

# جدول‌هایی که جایشان عوض شده؛ قالب: جدول قدیمی → جدول تازه
# ۱.۶۶.۱۱۱: جدول سنگین «هر خط با سربرگ تکرارشده» به دو جدولِ مرتبط شکسته شد.
MOVED_TABLES = {"fail_run_lines": "fail_report_lines"}

MODULE_FEATURES = {
    "storage": ['PrintHistory', 'fail_run_text', 'normalize_period', 'period_label', 'period_since'],
    "auth": ['UserStore', 'action_label', 'log_login_failure', 'log_login_startup', 'normalize_code', 'normalize_username', 'parse_quota', 'remember_username', 'remembered_username', 'role_label', 'validate_code', 'validate_password', 'validate_username'],
    "witness_store": ['WitnessStore', 'clean', 'default_template', 'normalize_barcode'],
    "watch_job_queue": ['WatchJobQueue'],
    "backup": ['create', 'daily_backup_dir', 'default_name', 'describe', 'ensure_daily_backup', 'inspect', 'restore', 'safety_copy'],
    "db": ['ServerConnection', 'connect', 'default_config', 'export_to_file', 'import_from_file', 'is_server_path', 'load_config', 'migrate', 'probe', 'save_config', 'server_tables', 'state', 'test_connection', 'translate'],
}

CLASS_METHODS = {
    "PrintHistory": {
        "clear_history": [],
        "export_csv": ['path'],
        "fail_lines_for_serial": ['serial'],
        "failed_items": [],
        "get_kv": ['key', 'default'],
        "history": ['limit', 'search', 'days'],
        "history_for_serial": ['serial'],
        "is_duplicate": ['unique_id', 'keys'],
        "is_printed": ['unique_id'],
        "period_days": [],
        "record_event": ['unique_id', 'filename', 'status', 'result', 'printer', 'detail', 'user', 'serial', 'test_date', 'test_time', 'test_status', 'confirmer', 'approval_reason', 'printed', 'print_error'],
        "record_fail_lines": ['parsed', 'lines'],
        "record_printed": ['unique_id', 'filename', 'status', 'printer', 'user', 'keys', 'detail', 'serial', 'test_date', 'test_time', 'test_status', 'confirmer', 'approval_reason'],
        "set_kv": ['key', 'value'],
        "set_period_days": ['value'],
        "stats": ['since', 'days'],
        "unique_fail_lines_for_serial": ['serial'],
        "user_profile": ['username', 'since', 'recent_days', 'recent_limit'],
    },
    "UserStore": {
        "action_counts": ['username'],
        "clear_events": [],
        "code_for": ['username'],
        "count_admins": [],
        "count_events": ['username', 'search', 'actions'],
        "create_user": ['username', 'password', 'role', 'code', 'permissions', 'dedup_parts', 'dup_quota_daily'],
        "dedup_parts_for": ['username'],
        "dedup_parts_global": [],
        "delete_user": ['username', 'current_user'],
        "ensure_default_users": [],
        "get_user": ['username'],
        "last_login": ['username'],
        "list_events": ['limit', 'username', 'search', 'actions', 'offset'],
        "list_users": [],
        "list_users_detailed": [],
        "log_event": ['username', 'action', 'actor', 'detail'],
        "permissions_for": ['username'],
        "reset_default_users": [],
        "set_code": ['username', 'code'],
        "set_dedup_parts": ['username', 'values'],
        "set_password": ['username', 'new_password'],
        "set_permissions": ['username', 'values'],
        "update_user": ['username', 'role', 'code', 'permissions', 'dedup_parts', 'current_user', 'new_username', 'dup_quota_daily'],
        "verify": ['username', 'password'],
        "verify_debug": ['username', 'password'],
    },
    "WitnessStore": {
        "barcode_owner": ['barcode', 'sample_id'],
        "by_barcode": ['barcode'],
        "by_code": ['code'],
        "copy": ['sample_id', 'code', 'new_code'],
        "count": [],
        "delete": ['sample_id', 'code'],
        "find": ['sample_id', 'code'],
        "get": ['sample_id'],
        "list": ['search'],
        "next_code": ['code', 'suffix_start'],
        "save": ['data'],
        "update_barcode": ['sample_id', 'code', 'barcode'],
        "update_copies": ['sample_id', 'code', 'copies'],
        "update_elements": ['sample_id', 'code', 'elements'],
        "update_font": ['sample_id', 'code', 'font_px'],
        "update_offsets": ['sample_id', 'code', 'x', 'y'],
        "update_render_mode": ['sample_id', 'code', 'render_mode'],
        "update_style": ['sample_id', 'code', 'style'],
    },
    "WatchJobQueue": {
        "claim": [],
        "counts": [],
        "enqueue": ['watch_root', 'path', 'signature'],
        "finish": ['job_id', 'claim_token', 'state', 'detail'],
        "list_uncertain": [],
        "recover_interrupted": ['policy'],
        "resolve_uncertain": ['job_id', 'retry'],
    },
}

PERMISSIONS = ['driver_settings', 'export_csv', 'folder', 'guide', 'history',
               'manage_users', 'manage_users_dedup', 'preview', 'print', 'printer',
               'settings', 'templates', 'view_codes', 'witness']
ROLE_DEFAULTS = {
    "admin": ['driver_settings', 'export_csv', 'folder', 'guide', 'history', 'manage_users',
              'manage_users_dedup', 'preview', 'print', 'printer', 'settings', 'templates',
              'view_codes', 'witness'],
    "operator": ['history', 'view_codes'],
    "maintenance": [],
    "network": [],
    "quality": [],
}

ROLES = ('admin', 'operator', 'maintenance', 'network', 'quality')
DEDUP_KEYS = ('serial', 'date', 'time', 'filename')


class TestFeaturesStillExist(unittest.TestCase):
    """هیچ تابع/کلاس/متدی از لایهٔ داده حذف نشده و هیچ پارامتری تنگ نشده."""

    def test_module_level_names(self):
        for name, module in MODULES.items():
            current = {key for key in vars(module) if not key.startswith("_")}
            lost = [item for item in MODULE_FEATURES[name] if item not in current]
            self.assertEqual(lost, [], "از %s حذف شد: %s" % (name, lost))

    def test_class_methods_and_parameters(self):
        for cls_name, expected in CLASS_METHODS.items():
            cls = CLASSES[cls_name]
            for method, params in expected.items():
                self.assertTrue(hasattr(cls, method),
                                "%s.%s حذف شده (قابلیت از دست می‌رود)" % (cls_name, method))
                current = list(inspect.signature(getattr(cls, method)).parameters)
                missing = [p for p in params if p not in current]
                self.assertEqual(missing, [],
                                 "%s.%s پارامترهایش را از دست داده: %s"
                                 % (cls_name, method, missing))

    def test_roles_and_dedup_parts(self):
        for role in ROLES:
            self.assertIn(role, permissions.ROLES, "نقش حذف شد: " + role)
        keys = tuple(key for key, _label in dedup.CATALOG)
        for key in DEDUP_KEYS:
            self.assertIn(key, keys, "بخش ضدتکرار حذف شد: " + key)

    def test_permission_catalog_and_defaults_are_kept(self):
        """کاتالوگ دسترسی‌ها و پیش‌فرض هر نقش نباید کوچک شود (maintenance/network/quality
        از ابتدا خالی‌اند — دسترسی به‌صورت موردی داده می‌شود)."""
        for permission in PERMISSIONS:
            self.assertIn(permission, permissions.ALL, "دسترسی حذف شد: " + permission)
        for role, expected in ROLE_DEFAULTS.items():
            current = sorted(permissions.defaults_for(role))
            lost = [item for item in expected if item not in current]
            self.assertEqual(lost, [], "دسترسی پیش‌فرضِ %s کم شد: %s" % (role, lost))


class TestSchemaNeverShrinks(unittest.TestCase):
    """جدول و ستون‌ها فقط اضافه می‌شوند؛ هیچ‌کدام حذف نمی‌شود."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "ict_printer.db")
        storage.PrintHistory(self.path)
        users = auth.UserStore(self.path)
        users.ensure_default_users()
        witness_store.WitnessStore(self.path)
        watch_job_queue.WatchJobQueue(self.path)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _columns(self, table):
        conn = sqlite3.connect(self.path)
        try:
            return [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]
        finally:
            conn.close()

    def _tables(self):
        conn = sqlite3.connect(self.path)
        try:
            return {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()

    def test_every_table_and_column_is_kept_or_explicitly_moved(self):
        """ستون یا هست، یا باید در MOVED_COLUMNS ثبت شده باشد (با مقصدِ واقعی)."""
        present = self._tables()
        for table, columns in SCHEMA.items():
            if table not in present:
                self.assertIn(table, MOVED_TABLES,
                              "جدول «%s» حذف شده و مقصدش ثبت نشده" % table)
                continue
            current = self._columns(table)
            for column in columns:
                if column in current:
                    continue
                self.assertIn((table, column), MOVED_COLUMNS,
                              "ستون «%s.%s» حذف شده و مقصدش ثبت نشده" % (table, column))

    def test_moved_columns_and_tables_have_real_destinations(self):
        present = self._tables()
        for (table, column), (new_table, new_column) in MOVED_COLUMNS.items():
            self.assertIn(new_table, present, "مقصدِ «%s.%s» وجود ندارد: %s"
                          % (table, column, new_table))
            self.assertIn(new_column, self._columns(new_table),
                          "ستونِ مقصدِ «%s.%s» وجود ندارد: %s.%s"
                          % (table, column, new_table, new_column))
        for old_table, new_table in MOVED_TABLES.items():
            self.assertIn(new_table, present,
                          "مقصدِ جدول «%s» وجود ندارد: %s" % (old_table, new_table))

    def test_write_tables_are_all_created(self):
        """همهٔ جدول‌هایی که برنامه روی آن‌ها می‌نویسد باید واقعاً ساخته شوند."""
        from test_db_write_paths import WRITE_TABLES, TRANSIENT_TABLES
        conn = sqlite3.connect(self.path)
        try:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        for table in WRITE_TABLES:
            if table in TRANSIENT_TABLES or table == "_backup_metadata":
                continue
            self.assertIn(table, tables, "جدول نوشتنی ساخته نشد: " + table)


class TestTheGuardItself(unittest.TestCase):
    """تسترِ خودِ نگهبان: مطمئن شویم واقعاً «گم‌شدن» را می‌گیرد، نه اینکه همیشه سبز باشد."""

    def setUp(self):
        self.case = TestSchemaNeverShrinks("test_every_table_and_column_is_kept_or_explicitly_moved")
        self.case.setUp()
        self.saved_columns = dict(MOVED_COLUMNS)
        self.saved_tables = dict(MOVED_TABLES)

    def tearDown(self):
        MOVED_COLUMNS.clear()
        MOVED_COLUMNS.update(self.saved_columns)
        MOVED_TABLES.clear()
        MOVED_TABLES.update(self.saved_tables)
        self.case.tearDown()

    def test_missing_column_without_registration_is_caught(self):
        SCHEMA["_probe_table"] = ["_probe_column"]
        try:
            with self.assertRaises(AssertionError):
                self.case.test_every_table_and_column_is_kept_or_explicitly_moved()
        finally:
            SCHEMA.pop("_probe_table", None)

    def test_fake_destination_is_caught(self):
        MOVED_COLUMNS[("events", "detail")] = ("_nowhere", "_nothing")
        with self.assertRaises(AssertionError):
            self.case.test_moved_columns_and_tables_have_real_destinations()

    def test_real_destination_passes(self):
        MOVED_COLUMNS[("events", "detail")] = ("events", "detail")
        self.case.test_moved_columns_and_tables_have_real_destinations()


if __name__ == "__main__":
    unittest.main(verbosity=2)
