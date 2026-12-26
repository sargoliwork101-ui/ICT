# ----------------------------------------------------------------
# Project: ICT Printer
# Module: تست ماژول دیتابیس مستقل (محلی/سرور) — نسخه ۱.۶۶.۵۵
# ----------------------------------------------------------------
"""ماژول `db`: دروازهٔ واحد دیتابیس — SQLite محلی (پیش‌فرض) یا MySQL سرور.

این تست‌ها (۱) قراردادهای API عمومی ماژول، (۲) ترجمهٔ SQL برای سرور،
(۳) اتصال/مهاجرت با یک pymysql قلابی، و (۴) اتصال سیم‌کشی UI/پل‌ها را
می‌سنجند. اتصال به MySQL واقعی عمداً اینجا پوشش داده نمی‌شود («تست با
دستگاه واقعی مانده»).
"""
import os
import sqlite3
import sys
import tempfile
import shutil
import unittest

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(TESTER_DIR, "..", "Code"))
sys.path.insert(0, CODE_DIR)
sys.path.insert(0, TESTER_DIR)

import config  # noqa: E402
import db  # noqa: E402


def _read(rel):
    with open(os.path.join(CODE_DIR, rel), encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------- قلاب pymysql
class _FakeServer:
    """یک «MySQL» کوچک در حافظه: فقط همان SQL هایی که db.py می‌فرستد."""

    def __init__(self):
        self.tables = {}          # name -> {"cols": [...], "rows": [dict]}
        self.log = []             # (sql, args)
        self.version = "8.0.36-fake"

    # -- کمکی --
    def _parse_create(self, sql):
        import re
        match = re.search(r"CREATE TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+"
                          r"`?(\w+)`?\s*\(", sql, re.IGNORECASE)
        if not match:
            return None, []
        name = match.group(1)
        # پیدا کردن بسته‌شدن پارانتز هم‌تراز
        depth, start, end = 0, match.end() - 1, None
        for index in range(start, len(sql)):
            if sql[index] == "(":
                depth += 1
            elif sql[index] == ")":
                depth -= 1
                if depth == 0:
                    end = index
                    break
        if end is None:
            return name, []
        cols = []
        depth, buf = 0, ""
        for char in sql[start + 1:end]:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            if char == "," and depth == 0:
                cols.append(buf.strip())
                buf = ""
            else:
                buf += char
        if buf.strip():
            cols.append(buf.strip())
        names = []
        pk = None
        for col in cols:
            first_raw = col.split()[0]
            first = first_raw.strip("`")
            if first_raw.startswith("`"):
                names.append(first)   # نامِ گیومه‌خورده = ستون (مثل `key`)
                if "PRIMARY KEY" in col.upper() and pk is None:
                    pk = first
                continue
            if first.upper() in ("PRIMARY", "UNIQUE", "CONSTRAINT", "CHECK",
                                 "FOREIGN", "KEY", "INDEX"):
                continue
            if "PRIMARY KEY" in col.upper() and pk is None:
                pk = first
            names.append(first)
        return name, names, pk


class _FakeCursor:
    def __init__(self, server):
        self.server = server
        self.description = None
        self._rows = []
        self._pos = 0

    def execute(self, sql, args=None):
        import re
        self.server.log.append((sql, args))
        self.description = None
        self._rows = []
        self._pos = 0
        stripped = sql.strip()
        upper = stripped.upper()

        if upper.startswith("SELECT VERSION()"):
            self._rows = [{"v": self.server.version}]
            self.description = (("v",),)
            return len(self._rows)
        if "INFORMATION_SCHEMA.TABLES" in upper:
            name = None
            if args:
                # پارامترها: [table_name?] — بسته به شکل سؤال
                for item in args:
                    if isinstance(item, str) and item in self.server.tables:
                        name = item
            self._rows = [{"name": table} for table in self.server.tables
                          if name is None or table == name]
            if name is None and "table_name=" in upper.replace(" ", ""):
                # پرسش تک‌جدولی با نام درون متن
                match = re.search(r"table_name\s*=\s*'(\w+)'", stripped, re.I)
                if match:
                    self._rows = [{"name": match.group(1)}
                                  for match in [match]
                                  if match.group(1) in self.server.tables]
            self.description = (("name",),)
            return len(self._rows)
        if "INFORMATION_SCHEMA.COLUMNS" in upper:
            table = None
            match = re.search(r"table_name\s*=\s*'(\w+)'", stripped, re.I)
            if match:
                table = match.group(1)
            if table is None and args:
                for item in args:
                    if isinstance(item, str) and item in self.server.tables:
                        table = item
            info = self.server.tables.get(table, {})
            self._rows = [{"name": col, "type": "text", "notnull": 0,
                           "dflt_value": None, "pk": 0}
                          for col in info.get("cols", [])]
            self.description = (("name",), ("type",))
            return len(self._rows)
        if upper.startswith("CREATE TABLE"):
            name, cols, pk = self.server._parse_create(sql)
            if name:
                info = self.server.tables.setdefault(
                    name, {"cols": cols, "rows": []})
                if pk and not info.get("pk"):
                    info["pk"] = pk
            return 0
        if upper.startswith("CREATE INDEX") or upper.startswith("CREATE UNIQUE"):
            return 0
        if upper.startswith("REPLACE INTO") or upper.startswith("INSERT INTO"):
            match = re.search(r"INSERT INTO\s+`?(\w+)`?", stripped, re.I)
            table = match.group(1)
            info = self.server.tables.setdefault(table, {"cols": [], "rows": []})
            # ستون‌ها از پارانتزِ بعد از نام جدول (بدون خودِ نام جدول)
            cols_match = re.search(r"INSERT\s+INTO\s+`?\w+`?\s*\(([^)]*)\)",
                                   stripped, re.I)
            if cols_match:
                cols = [c.strip().strip("`") for c in cols_match.group(1).split(",")
                       if c.strip()]
            else:
                cols = []
            if args is None:
                args = ()
            if not isinstance(args, (list, tuple)):
                args = (args,)
            if len(args) == 1 and cols and len(cols) > 1 \
                    and isinstance(args[0], (list, tuple)):
                values_list = args[0]
            else:
                values_list = [args]
            for values in values_list:
                row = dict(zip(cols, values))
                # کلید اصلی تکراری → همان خطای IntegrityError واقعی
                pk_col = info.get("pk")
                err_ns = getattr(self.server, "err_ns", None)
                if (pk_col and pk_col in row and err_ns is not None
                        and any(r.get(pk_col) == row.get(pk_col)
                                for r in info["rows"])):
                    raise err_ns.IntegrityError(
                        f"Duplicate entry for key '{pk_col}'")
                if upper.startswith("REPLACE INTO"):
                    info["rows"] = [r for r in info["rows"]
                                    if all(r.get(c) != row.get(c)
                                           for c in cols[:1])] + [row]
                else:
                    info["rows"].append(row)
            if not info["cols"]:
                info["cols"] = cols
            return len(values_list)
        if upper.startswith("DELETE FROM"):
            match = re.search(r"DELETE FROM\s+`?(\w+)`?", stripped, re.I)
            if match and match.group(1) in self.server.tables:
                count = len(self.server.tables[match.group(1)]["rows"])
                self.server.tables[match.group(1)]["rows"] = []
                return count
            return 0
        if upper.startswith("SELECT"):
            match = re.search(r"FROM\s+`?(\w+)`?", stripped, re.I)
            if match and match.group(1) in self.server.tables:
                info = self.server.tables[match.group(1)]
                self._rows = [dict(row) for row in info["rows"]]
                self.description = tuple((col,) for col in info["cols"]) or \
                    (("x",),)
                if "COUNT(*)" in upper.replace(" ", "").upper():
                    self._rows = [{"c": len(info["rows"])}]
                    self.description = (("c",),)
                return len(self._rows)
            self._rows = []
            return 0
        return 0

    def executemany(self, sql, seq):
        total = 0
        for args in seq:
            total += self.execute(sql, args)
        return total

    def fetchall(self):
        rows = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rows

    def fetchone(self):
        if self._pos < len(self._rows):
            row = self._rows[self._pos]
            self._pos += 1
            return row
        return None

    def close(self):
        pass


class _FakePymysqlConn:
    def __init__(self, server):
        self.server = server

    def cursor(self, cursor_class=None):
        return _FakeCursor(self.server)

    def commit(self):
        self.server.log.append(("__commit__", None))

    def rollback(self):
        self.server.log.append(("__rollback__", None))

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if exc[0]:
            self.rollback()
        else:
            self.commit()
        return False


def make_fake_pymysql(server, fail_with=None):
    """یک ماژول pymysql قلابی برای تزریق به sys.modules.

    ``server`` می‌تواند یک سرور تنها یا دیکشنری ``{host: server}``
    باشد (برای تستِ جابجایی بین دو سرور).
    """
    import types
    module = types.ModuleType("pymysql")
    err = types.ModuleType("pymysql.err")

    class IntegrityError(Exception):
        pass

    class OperationalError(Exception):
        pass

    class MySQLError(Exception):
        pass

    err.IntegrityError = IntegrityError
    err.OperationalError = OperationalError
    err.MySQLError = MySQLError
    module.err = err
    cursors = types.ModuleType("pymysql.cursors")

    class DictCursor:
        pass

    cursors.DictCursor = DictCursor
    module.cursors = cursors

    def connect(**kwargs):
        if fail_with:
            raise fail_with
        if isinstance(server, dict):
            chosen = server.get(kwargs.get("host"))
            if chosen is None and server:
                chosen = next(iter(server.values()))
        else:
            chosen = server
        chosen.connect_kwargs = kwargs
        return _FakePymysqlConn(chosen)

    module.connect = connect
    module.__fake__ = True
    for target in (list(server.values()) if isinstance(server, dict)
                   else [server]):
        target.err_ns = err
    return module


# ---------------------------------------------------------------- تست‌ها
class TestDbContract(unittest.TestCase):
    """قراردادهای پایهٔ ماژول."""

    def test_module_has_core_entry_points(self):
        for name in ("connect", "translate", "test_connection", "migrate",
                     "state", "load_config", "save_config"):
            self.assertTrue(callable(getattr(db, name, None)), name)

    def test_default_mode_is_local(self):
        cfg = db.default_config()
        self.assertEqual(cfg["mode"], "local")

    def test_config_roundtrip(self):
        folder = tempfile.mkdtemp(prefix="dbcfg-")
        try:
            path = os.path.join(folder, "db_config.json")
            cfg = db.default_config()
            cfg.update({"mode": "server", "host": "10.0.0.5", "port": 3307,
                        "user": "u", "password": "p", "name": "ict"})
            db.save_config(cfg, cfg_path=path)
            loaded = db.load_config(cfg_path=path)
            self.assertEqual(loaded["mode"], "server")
            self.assertEqual(loaded["host"], "10.0.0.5")
            self.assertEqual(loaded["port"], 3307)
            self.assertEqual(loaded["name"], "ict")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_broken_config_file_falls_back_to_defaults(self):
        folder = tempfile.mkdtemp(prefix="dbcfg-")
        try:
            path = os.path.join(folder, "db_config.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            loaded = db.load_config(cfg_path=path)
            self.assertEqual(loaded["mode"], "local")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_connect_local_returns_sqlite(self):
        folder = tempfile.mkdtemp(prefix="dbconn-")
        try:
            path = os.path.join(folder, "x.db")
            conn = db.connect(path)
            try:
                self.assertIsInstance(conn, sqlite3.Connection)
            finally:
                conn.close()
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class TestTranslate(unittest.TestCase):
    """ترجمهٔ SQL برای MySQL — توابع خالص."""

    def test_question_marks_become_percent_s(self):
        out = db.translate("SELECT * FROM users WHERE username = ? AND hash = ?")
        self.assertEqual(out, "SELECT * FROM users WHERE username = %s "
                              "AND hash = %s")

    def test_question_mark_inside_string_untouched(self):
        out = db.translate("SELECT * FROM t WHERE a = 'what?' AND b = ?")
        self.assertIn("'what?'", out)
        self.assertIn("= %s", out)

    def test_insert_or_replace(self):
        out = db.translate("INSERT OR REPLACE INTO user_meta(key, value) "
                           "VALUES (?, ?)")
        self.assertTrue(out.upper().startswith("REPLACE INTO"))
        self.assertNotIn("INSERT OR REPLACE", out)

    def test_on_conflict_upsert(self):
        out = db.translate("INSERT INTO kv(key, value) VALUES(?, ?) "
                           "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
        self.assertIn("ON DUPLICATE KEY UPDATE", out)
        self.assertIn("value=VALUES(value)", out)
        self.assertNotIn("excluded", out)

    def test_key_identifier_backticked(self):
        out = db.translate("SELECT value FROM kv WHERE key = ?")
        self.assertIn("`key`", out)
        self.assertNotIn(" WHERE key ", out)

    def test_key_inside_string_untouched(self):
        out = db.translate("UPDATE users SET code = 'key' WHERE username = ?")
        self.assertIn("'key'", out)
        self.assertNotIn("`key`", out)

    def test_ddl_text_primary_key(self):
        out = db.translate("CREATE TABLE IF NOT EXISTS kv(\n"
                           "                key TEXT PRIMARY KEY,\n"
                           "                value TEXT)")
        self.assertIn("`key` VARCHAR(191) PRIMARY KEY", out)
        self.assertNotIn("key TEXT", out)

    def test_ddl_text_default_and_plain(self):
        out = db.translate("CREATE TABLE t(a TEXT NOT NULL DEFAULT '', "
                           "b TEXT NOT NULL, c TEXT)")
        self.assertIn("a VARCHAR(1000) NOT NULL DEFAULT ''", out)
        self.assertIn("b MEDIUMTEXT NOT NULL", out)
        self.assertIn("c MEDIUMTEXT", out)
        self.assertNotIn(" TEXT", out)

    def test_ddl_autoincrement(self):
        out = db.translate("CREATE TABLE IF NOT EXISTS events(\n"
                           "                id INTEGER PRIMARY KEY AUTOINCREMENT,\n"
                           "                x TEXT)")
        self.assertIn("AUTO_INCREMENT", out)
        self.assertNotIn("AUTOINCREMENT", out)

    def test_ddl_keeps_if_not_exists_and_check(self):
        out = db.translate("CREATE TABLE IF NOT EXISTS users(\n"
                           "username TEXT PRIMARY KEY,\n"
                           "role TEXT NOT NULL CHECK(role IN ('admin')))")
        self.assertIn("CREATE TABLE IF NOT EXISTS users", out)
        self.assertIn("CHECK(role IN ('admin'))", out)


class TestServerPath(unittest.TestCase):
    """تشخیص «آیا این مسیر، دیتابیس اصلی در حالت سرور است؟»"""

    def setUp(self):
        self._db_path = config.DB_PATH
        self._cfg_path = db._config_path
        self._tmp = tempfile.mkdtemp(prefix="dbsrv-")
        config.DB_PATH = os.path.join(self._tmp, "ict_printer.db")
        db._config_path = lambda: os.path.join(self._tmp, "db_config.json")

    def tearDown(self):
        config.DB_PATH = self._db_path
        db._config_path = self._cfg_path
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_local_mode_never_server(self):
        cfg = db.default_config()
        self.assertFalse(db.is_server_path(config.DB_PATH, cfg=cfg))
        self.assertFalse(db.is_server_path("/other/file.db", cfg=cfg))

    def test_server_mode_only_main_path(self):
        cfg = db.default_config()
        cfg["mode"] = "server"
        self.assertTrue(db.is_server_path(config.DB_PATH, cfg=cfg))
        self.assertTrue(db.is_server_path(
            os.path.join(self._tmp, "watch_queue.db"), cfg=cfg) is False)


class TestServerConnection(unittest.TestCase):
    """رفتار اتصال سرور: ترجمه، PRAGMA، نگاشت خطا، commit."""

    def setUp(self):
        self.server = _FakeServer()
        self._saved = sys.modules.get("pymysql")
        sys.modules["pymysql"] = make_fake_pymysql(self.server)
        self._cfg_path = db._config_path
        self._tmp = tempfile.mkdtemp(prefix="dbconn2-")
        db._config_path = lambda: os.path.join(self._tmp, "db_config.json")
        self.conn = db._server_conn(db.default_config())

    def tearDown(self):
        try:
            self.conn.close()
        finally:
            if self._saved is None:
                sys.modules.pop("pymysql", None)
            else:
                sys.modules["pymysql"] = self._saved
            db._config_path = self._cfg_path
            shutil.rmtree(self._tmp, ignore_errors=True)

    def test_execute_translates_placeholders(self):
        cursor = self.conn.execute("SELECT * FROM users WHERE username = ?",
                                   ("admin",))
        self.assertIsNotNone(cursor)
        sql, args = self.server.log[-1]
        self.assertIn("%s", sql)
        self.assertNotIn("?", sql.replace("%s", ""))
        self.assertEqual(args, ("admin",))

    def test_row_factory_assignment_tolerated(self):
        import sqlite3 as _sqlite3
        self.conn.row_factory = _sqlite3.Row   # نباید خطا بدهد
        cursor = self.conn.execute("SELECT VERSION() AS v")
        row = cursor.fetchone()
        self.assertEqual(row["v"], self.server.version)

    def test_pragma_table_info_becomes_information_schema(self):
        self.server.tables["users"] = {"cols": ["username", "role"],
                                       "rows": []}
        cursor = self.conn.execute("PRAGMA table_info(users)")
        rows = cursor.fetchall()
        self.assertEqual([row["name"] for row in rows],
                         ["username", "role"])

    def test_pragma_journal_is_noop(self):
        cursor = self.conn.execute("PRAGMA journal_mode=WAL")
        self.assertEqual(cursor.fetchall(), [])

    def test_integrity_error_mapped_to_sqlite(self):
        def boom(**kwargs):
            raise sys.modules["pymysql"].err.IntegrityError("dup")

        saved_connect = sys.modules["pymysql"].connect
        sys.modules["pymysql"].connect = boom
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn = db._server_conn(db.default_config())
                try:
                    conn.execute("INSERT INTO users(username) VALUES (%s)",
                                 ("a",))
                    # اگر خطا از cursor نیامد، خودِ اتصال جعلی است — رد شود
                    raise AssertionError("expected failure")
                except AssertionError:
                    raise
                except sqlite3.IntegrityError:
                    raise
                finally:
                    conn.close()
        finally:
            sys.modules["pymysql"].connect = saved_connect

    def test_with_block_commits(self):
        with self.conn as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS kv(`key` VARCHAR(191), "
                         "value MEDIUMTEXT)")
        self.assertTrue(any(entry[0] == "__commit__"
                            for entry in self.server.log))


class TestTestConnection(unittest.TestCase):
    """دکمهٔ «تست اتصال»."""

    def setUp(self):
        self._saved = sys.modules.get("pymysql")
        self._tmp = tempfile.mkdtemp(prefix="dbtest-")
        self._cfg_path = db._config_path
        db._config_path = lambda: os.path.join(self._tmp, "db_config.json")

    def tearDown(self):
        if self._saved is None:
            sys.modules.pop("pymysql", None)
        else:
            sys.modules["pymysql"] = self._saved
        db._config_path = self._cfg_path
        shutil.rmtree(self._tmp, ignore_errors=True)

    @staticmethod
    def _server_cfg():
        cfg = db.default_config()
        cfg.update({"mode": "server", "host": "127.0.0.1", "user": "u",
                    "name": "ict"})
        return cfg

    def test_ok_with_fake_server(self):
        server = _FakeServer()
        sys.modules["pymysql"] = make_fake_pymysql(server)
        result = db.test_connection(self._server_cfg())
        self.assertTrue(result["ok"], result)
        self.assertIn("8.0", result.get("version", ""))

    def test_missing_pymysql_is_persian_error(self):
        sys.modules.pop("pymysql", None)
        sys.modules["pymysql"] = None   # import ناموفق می‌شود
        try:
            result = db.test_connection(self._server_cfg())
        finally:
            del sys.modules["pymysql"]
        self.assertFalse(result["ok"])
        self.assertIn("pymysql", result["message"])

    def test_connection_failure_reports_persian_message(self):
        sys.modules["pymysql"] = make_fake_pymysql(
            _FakeServer(),
            fail_with=Exception("Access denied for user 'root'"))
        result = db.test_connection(self._server_cfg())
        self.assertFalse(result["ok"])
        self.assertIn("Access denied", result["message"])

    def test_incomplete_server_config_rejected(self):
        cfg = db.default_config()
        cfg.update({"mode": "server", "host": "", "user": "", "name": ""})
        sys.modules["pymysql"] = make_fake_pymysql(_FakeServer())
        result = db.test_connection(cfg)
        self.assertFalse(result["ok"])


class TestMigrate(unittest.TestCase):
    """انتقال داده‌ها: محلی ← سرور و برگشت."""

    def setUp(self):
        self._saved = sys.modules.get("pymysql")
        self._tmp = tempfile.mkdtemp(prefix="dbmig-")
        self._db_path = config.DB_PATH
        self._cfg_path = db._config_path
        config.DB_PATH = os.path.join(self._tmp, "ict_printer.db")
        db._config_path = lambda: os.path.join(self._tmp, "db_config.json")
        # دیتابیس محلی واقعی با چند ردیف
        conn = sqlite3.connect(config.DB_PATH)
        with conn:
            conn.execute("CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO kv(key, value) VALUES('a', '1')")
            conn.execute("INSERT INTO kv(key, value) VALUES('b', '2')")
            conn.execute("CREATE TABLE users(username TEXT PRIMARY KEY, "
                         "role TEXT NOT NULL, salt TEXT NOT NULL, "
                         "hash TEXT NOT NULL, code TEXT NOT NULL DEFAULT '', "
                         "permissions TEXT NOT NULL DEFAULT '', "
                         "dedup_parts TEXT, "
                         "dup_quota_daily INTEGER NOT NULL DEFAULT 0, "
                         "created_at TEXT NOT NULL)")
            conn.execute("INSERT INTO users(username, role, salt, hash, "
                         "code, permissions, dedup_parts, dup_quota_daily, "
                         "created_at) VALUES('nima', 'operator', 's', 'h', "
                         "'', 'history', '', 0, '2026-01-01')")
        conn.close()
        self.server = _FakeServer()
        sys.modules["pymysql"] = make_fake_pymysql(self.server)
        self.cfg = db.default_config()
        self.cfg.update({"mode": "server", "host": "127.0.0.1", "user": "u",
                         "name": "ict"})

    def tearDown(self):
        if self._saved is None:
            sys.modules.pop("pymysql", None)
        else:
            sys.modules["pymysql"] = self._saved
        config.DB_PATH = self._db_path
        db._config_path = self._cfg_path
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_migrate_to_server_copies_tables_and_rows(self):
        result = db.migrate("server", cfg=self.cfg)
        self.assertTrue(result["ok"], result)
        self.assertIn("kv", self.server.tables)
        self.assertIn("users", self.server.tables)
        self.assertEqual(len(self.server.tables["kv"]["rows"]), 2)
        self.assertEqual(len(self.server.tables["users"]["rows"]), 1)
        # حالت ذخیره شد
        self.assertEqual(db.load_config()["mode"], "server")

    def test_migrate_to_server_requires_working_connection(self):
        sys.modules["pymysql"] = make_fake_pymysql(
            _FakeServer(), fail_with=Exception("down"))
        result = db.migrate("server", cfg=self.cfg)
        self.assertFalse(result["ok"])
        self.assertEqual(db.load_config()["mode"], "local")

    def test_migrate_back_to_local(self):
        self.assertTrue(db.migrate("server", cfg=self.cfg)["ok"])
        result = db.migrate("local")
        self.assertTrue(result["ok"], result)
        self.assertEqual(db.load_config()["mode"], "local")
        conn = sqlite3.connect(config.DB_PATH)
        try:
            rows = conn.execute("SELECT COUNT(*) FROM kv").fetchone()[0]
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(rows, 2)
        self.assertEqual(users, 1)

    def test_state_reports_mode_and_fields(self):
        state = db.state()
        self.assertEqual(state["mode"], "local")
        self.assertIn("host", state)
        self.assertIn("db_path", state)


class TestMergeSwitch(unittest.TestCase):
    """جابجایی بین سرورها: پیدا کردن → تأیید کاربر → بازنویسی + بک‌آپ.

    قاعدهٔ صاحب پروژه (۱.۶۶.۵۷): روی سرور جدید «بازنویسی» بهتر است چون
    دادهٔ این سمتِ برنامه تازه‌تر است — اما اول محتوای مقصد پیدا (پروب) و
    بعد با تأیید کاربر بازنویسی می‌شود؛ بک‌آپ هم از قبلی‌ها گرفته می‌شود.
    """

    def setUp(self):
        self._saved = sys.modules.get("pymysql")
        self._tmp = tempfile.mkdtemp(prefix="dbmerge-")
        self._db_path = config.DB_PATH
        self._cfg_path = db._config_path
        config.DB_PATH = os.path.join(self._tmp, "ict_printer.db")
        db._config_path = lambda: os.path.join(self._tmp, "db_config.json")
        conn = sqlite3.connect(config.DB_PATH)
        with conn:
            conn.execute("CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO kv(key, value) VALUES('a', '1')")
            conn.execute("INSERT INTO kv(key, value) VALUES('b', '2')")
        conn.close()
        self.server_a = _FakeServer()
        self.server_b = _FakeServer()
        sys.modules["pymysql"] = make_fake_pymysql(
            {"10.0.0.1": self.server_a, "10.0.0.2": self.server_b})
        self.cfg_a = db.default_config()
        self.cfg_a.update({"mode": "server", "host": "10.0.0.1",
                           "user": "u", "name": "ict"})
        self.cfg_b = db.default_config()
        self.cfg_b.update({"mode": "server", "host": "10.0.0.2",
                           "user": "u", "name": "ict"})

    def tearDown(self):
        if self._saved is None:
            sys.modules.pop("pymysql", None)
        else:
            sys.modules["pymysql"] = self._saved
        config.DB_PATH = self._db_path
        db._config_path = self._cfg_path
        shutil.rmtree(self._tmp, ignore_errors=True)

    @staticmethod
    def _keys(server, table="kv"):
        info = server.tables.get(table) or {"rows": []}
        return {row.get("key") for row in info["rows"]}

    def test_probe_reports_target_contents(self):
        # سرور مقصد خالی
        probe = db.probe(cfg=self.cfg_b)
        self.assertTrue(probe["ok"], probe)
        self.assertTrue(probe.get("empty"))
        # سرور مقصد پُر
        self.server_b.tables["kv"] = {"cols": ["key", "value"],
                                      "pk": "key",
                                      "rows": [{"key": "x", "value": "1"}]}
        probe = db.probe(cfg=self.cfg_b)
        self.assertTrue(probe["ok"], probe)
        self.assertFalse(probe.get("empty"))
        self.assertGreaterEqual(probe.get("tables", 0), 1)
        self.assertGreaterEqual(probe.get("rows", 0), 1)

    def test_switch_a_to_b_overwrites_target(self):
        self.assertTrue(db.migrate("server", cfg=self.cfg_a)["ok"])
        self.server_a.tables["kv"]["rows"].append({"key": "z", "value": "9"})
        # B از قبل چیز دیگری دارد (باید جایگزین شود)
        self.server_b.tables["kv"] = {"cols": ["key", "value"], "pk": "key",
                                      "rows": [{"key": "old",
                                                "value": "OLD"}]}
        result = db.migrate("server", cfg=self.cfg_b, backup=True)
        self.assertTrue(result["ok"], result)
        # بازنویسی: فقط دادهٔ A روی B هست؛ ردیف قدیمی B رفته
        self.assertEqual(self._keys(self.server_b), {"a", "b", "z"})
        # A دست‌نخورده می‌ماند
        self.assertEqual(self._keys(self.server_a), {"a", "b", "z"})
        self.assertEqual(db.load_config()["host"], "10.0.0.2")

    def test_switch_takes_backup_of_previous_server(self):
        self.assertTrue(db.migrate("server", cfg=self.cfg_a)["ok"])
        self.server_a.tables["kv"]["rows"].append({"key": "z", "value": "9"})
        result = db.migrate("server", cfg=self.cfg_b, backup=True)
        self.assertTrue(result["ok"], result)
        backups = [name for name in os.listdir(self._tmp)
                   if "before-switch" in name and name.endswith(".db")]
        self.assertEqual(len(backups), 1, backups)
        conn = sqlite3.connect(os.path.join(self._tmp, backups[0]))
        try:
            keys = {row[0] for row in conn.execute("SELECT key FROM kv")}
        finally:
            conn.close()
        self.assertEqual(keys, {"a", "b", "z"})

    def test_switch_without_backup_keeps_no_extra_file(self):
        self.assertTrue(db.migrate("server", cfg=self.cfg_a)["ok"])
        result = db.migrate("server", cfg=self.cfg_b, backup=False)
        self.assertTrue(result["ok"], result)
        backups = [name for name in os.listdir(self._tmp)
                   if "before-switch" in name]
        self.assertEqual(backups, [])
        self.assertEqual(self._keys(self.server_b), {"a", "b"})

    def test_overwrite_backs_up_destination_before_replacing(self):
        # مقصد پُر است → قبل از بازنویسی، نسخهٔ امن از خودِ مقصد
        self.server_b.tables["kv"] = {"cols": ["key", "value"], "pk": "key",
                                      "rows": [{"key": "old",
                                                "value": "OLD"}]}
        self.assertTrue(db.migrate("server", cfg=self.cfg_a)["ok"])
        result = db.migrate("server", cfg=self.cfg_b, backup=False)
        self.assertTrue(result["ok"], result)
        safety = result.get("safety_path") or ""
        self.assertTrue(safety and os.path.isfile(safety), result)
        conn = sqlite3.connect(safety)
        try:
            keys = {row[0] for row in conn.execute("SELECT key FROM kv")}
        finally:
            conn.close()
        self.assertIn("old", keys)   # دادهٔ قدیمی مقصد در بک‌آپ مانده

    def test_switch_from_local_to_empty_server_builds_all(self):
        # اولین بار: مقصد خالی → همه چیز ساخته می‌شود
        probe = db.probe(cfg=self.cfg_b)
        self.assertTrue(probe.get("empty"))
        result = db.migrate("server", cfg=self.cfg_b, backup=False)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self._keys(self.server_b), {"a", "b"})
        probe = db.probe(cfg=self.cfg_b)
        self.assertFalse(probe.get("empty"))

    def test_overwrite_is_idempotent(self):
        self.assertTrue(db.migrate("server", cfg=self.cfg_a)["ok"])
        first = sorted(self._keys(self.server_a))
        self.assertTrue(db.migrate("server", cfg=self.cfg_a, backup=False)["ok"])
        self.assertEqual(sorted(self._keys(self.server_a)), first)

    def test_auto_id_table_overwrites_cleanly(self):
        cols = ("id INTEGER PRIMARY KEY AUTOINCREMENT, unique_id TEXT, "
                "result TEXT NOT NULL, created_at TEXT NOT NULL")
        conn = sqlite3.connect(config.DB_PATH)
        with conn:
            conn.execute(f"CREATE TABLE IF NOT EXISTS events({cols})")
            conn.execute("INSERT INTO events(id, unique_id, result, "
                         "created_at) VALUES(1, 'r1', 'printed', "
                         "'2026-01-01')")
        conn.close()
        result = db.migrate("server", cfg=self.cfg_a, backup=False)
        self.assertTrue(result["ok"], result)
        rows = self.server_a.tables.get("events", {}).get("rows") or []
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].get("unique_id"), "r1")
        self.assertEqual(rows[0].get("id"), 1)   # شناسهٔ خودِ مبدأ حفظ می‌شود


class TestWiringContracts(unittest.TestCase):
    """سیم‌کشی: پل، UI، انتقال داده در پشتیبان/راه‌انداز."""

    def test_desktop_api_db_endpoints_admin_only(self):
        src = _read("desktop_api.py")
        for method in ("db_state", "db_test", "db_migrate"):
            index = src.find("def " + method)
            self.assertNotEqual(index, -1, method)
            decorator = src.rfind("@", 0, index)
            self.assertIn("@_admin_only", src[decorator:index],
                          f"{method} باید فقط ادمین باشد")

    def test_storage_auth_witness_use_gateway(self):
        for name in ("storage.py", "auth.py", "witness_store.py"):
            src = _read(name)
            self.assertIn("db.connect(", src, name)

    def test_db_setup_uses_server_branch(self):
        src = _read("db_setup.py")
        self.assertIn("is_server_path", src)

    def test_backup_uses_server_branch(self):
        src = _read("backup.py")
        self.assertIn("is_server_path", src)
        self.assertIn("export_to_file", src)

    def test_index_html_db_tab(self):
        src = open(os.path.join(CODE_DIR, "..", "ui", "index.html"),
                   encoding="utf-8").read()
        for needle in ('data-sub="db"', 'id="set-db"', 'id="db-mode"',
                       'id="db-host"', 'id="db-test"', 'id="db-go-server"',
                       'id="db-go-local"', 'id="db-status"'):
            self.assertIn(needle, src, needle)

    def test_app_js_db_loader(self):
        src = open(os.path.join(CODE_DIR, "..", "ui", "app.js"),
                   encoding="utf-8").read()
        # ۱.۶۶.۱۳۷: تبِ «ورود ادمین» (security) دوم اضافه شد
        self.assertIn("'theme', 'security', 'print', 'text', 'backup', 'driver', 'db'",
                      src)
        self.assertIn("async function loadDb(", src)
        self.assertIn("name === 'db'", src)
        self.assertIn("db_migrate", src)

    def test_printer_app_db_tab(self):
        src = _read("printer_app.py")
        self.assertIn("tab_db", src)
        self.assertIn('nb.add(tab_db', src)
        self.assertIn("db.test_connection", src)
        self.assertIn("db.migrate", src)

    def test_switch_flow_probes_then_overwrites(self):
        """پیدا کردن محتوای مقصد → تأیید کاربر → بازنویسی (+ بک‌آپ)."""
        root = os.path.abspath(os.path.join(CODE_DIR, ".."))
        js = open(os.path.join(root, "ui", "app.js"), encoding="utf-8").read()
        self.assertIn("dbMode === 'server'", js)     # سؤال بک‌آپ فقط از سرور
        self.assertIn("نسخهٔ امن (بک‌آپ) از سرور فعلی", js)
        self.assertIn("call('db_probe', 'server', dbCfg())", js)
        self.assertIn("سرور جدید خالی است", js)
        self.assertIn("بازنویسی شود؟", js)
        self.assertIn("call('db_migrate', 'server', dbCfg(), backup)", js)
        # پروبِ قبل از migrate در هر دو UI
        self.assertLess(js.index("call('db_probe'"),
                        js.index("call('db_migrate'"))
        app = _read("printer_app.py")
        self.assertIn("نسخهٔ امن (بک‌آپ)", app)
        self.assertIn("db.probe(_db_cfg())", app)
        self.assertIn("سرور جدید خالی است", app)
        self.assertIn("بازنویسی شود؟", app)
        self.assertIn('db.migrate("server", cfg=_db_cfg(), backup=backup)',
                      app)
        self.assertLess(app.index("db.probe("),
                        app.index('db.migrate("server"'))
        api = _read("desktop_api.py")
        self.assertIn('def db_probe(self, target="server", cfg=None)', api)
        self.assertIn("return db.probe(cfg)", api)
        self.assertIn('def db_migrate(self, target="server", cfg=None, '
                      'backup=True)', api)
        self.assertIn("db.migrate(target, cfg=cfg, backup=backup)", api)
        gate = _read("db.py")
        self.assertIn("def probe(cfg=None)", gate)
        self.assertIn("def migrate(target, cfg=None, backup=True)", gate)
        # بازنویسی: DELETE برگشته است (پاک‌سازی مقصد قبل از ریختن)
        self.assertIn("DELETE FROM `{table}`", gate)

    def test_requirements_include_pymysql(self):
        root = os.path.abspath(os.path.join(CODE_DIR, ".."))
        req = open(os.path.join(root, "requirements-ui.txt"),
                   encoding="utf-8").read()
        self.assertIn("pymysql", req)


if __name__ == "__main__":
    unittest.main()
