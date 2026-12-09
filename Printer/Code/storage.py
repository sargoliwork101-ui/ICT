# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تاریخچهٔ چاپ و تنظیمات (SQLite محلی — نگهداری تا ابد)
# Version: 1.31.12
# -------------------------------------------------------------------

import csv
import os
import sqlite3
from datetime import datetime


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


class PrintHistory:
    """تاریخچهٔ چاپ؛ هر «چاپ موفق» فقط یک‌بار per شناسه ثبت می‌شود (قانون ضدچاپ تکراری)."""

    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with _connect(db_path) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS printed_ids(
                unique_id TEXT PRIMARY KEY,
                printed_at TEXT NOT NULL,
                printer TEXT,
                status TEXT,
                filename TEXT)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unique_id TEXT,
                filename TEXT,
                status TEXT,
                result TEXT NOT NULL,   -- printed | duplicate | failed | error
                printer TEXT,
                detail TEXT,
                created_at TEXT NOT NULL)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS kv(
                key TEXT PRIMARY KEY,
                value TEXT)""")

    # ---- تنظیمات کاربر (کلید/مقدار) ----
    def get_kv(self, key, default=""):
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_kv(self, key, value):
        with _connect(self.db_path) as conn:
            conn.execute("INSERT INTO kv(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, str(value)))

    # ---- ضدچاپ تکراری ----
    def is_printed(self, unique_id):
        if not unique_id:
            return False
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT 1 FROM printed_ids WHERE unique_id=?",
                               (unique_id,)).fetchone()
        return row is not None

    def record_printed(self, unique_id, filename, status, printer):
        now = datetime.now().isoformat(timespec="seconds")
        with _connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO printed_ids(unique_id, printed_at, printer, status, filename) "
                         "VALUES(?, ?, ?, ?, ?)",
                         (unique_id, now, printer, status, filename))
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, detail, created_at) "
                         "VALUES(?, ?, ?, 'printed', ?, '', ?)",
                         (unique_id, filename, status, printer, now))

    def record_event(self, unique_id, filename, status, result, printer="", detail=""):
        now = datetime.now().isoformat(timespec="seconds")
        with _connect(self.db_path) as conn:
            conn.execute("INSERT INTO events(unique_id, filename, status, result, printer, detail, created_at) "
                         "VALUES(?, ?, ?, ?, ?, ?, ?)",
                         (unique_id, filename, status, result, printer, str(detail), now))

    # ---- تاریخچه ----
    def history(self, limit=500, search=""):
        sql = "SELECT * FROM events"
        params = []
        if search:
            sql += (" WHERE unique_id LIKE ? OR filename LIKE ? OR status LIKE ?"
                    " OR result LIKE ? OR detail LIKE ?")
            like = f"%{search}%"
            params = [like] * 5
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with _connect(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def stats(self):
        with _connect(self.db_path) as conn:
            printed = conn.execute("SELECT COUNT(*) c FROM events WHERE result='printed'").fetchone()["c"]
            failed = conn.execute("SELECT COUNT(*) c FROM events WHERE result='failed'").fetchone()["c"]
            dup = conn.execute("SELECT COUNT(*) c FROM events WHERE result='duplicate'").fetchone()["c"]
        return {"printed": printed, "failed": failed, "duplicates": dup}

    def export_csv(self, path):
        rows = self.history(limit=10**9)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=["id", "created_at", "result", "status",
                                                    "unique_id", "filename", "printer", "detail"])
            writer.writeheader()
            for r in rows:
                writer.writerow(r)

    # ---- تلاش دوباره برای چاپ‌های ناموفق ----
    def failed_items(self):
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT DISTINCT unique_id, filename FROM events WHERE result='failed'").fetchall()
        return [dict(r) for r in rows]
