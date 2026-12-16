# -------------------------------------------------------------------
# Module: Database Core
# Description: Connection handling, Initialization, and Config
# -------------------------------------------------------------------

import sqlite3
import os
import logging
from contextlib import contextmanager

logger = logging.getLogger(__name__)

class DatabaseCore:
    def __init__(self, db_name="ict_data.db"):
        app_data_dir = os.path.join(os.getenv('APPDATA', os.path.expanduser("~")), "ICTAnalyzerPro")
        try:
            if not os.path.exists(app_data_dir):
                os.makedirs(app_data_dir)
            self.db_path = os.path.join(app_data_dir, db_name)
            logger.info("Database Path: %s", self.db_path)
        except Exception:
            logger.exception("Failed to create AppData dir")
            self.db_path = db_name
            
        self.init_db()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA cache_size=-128000;") 
        try:
            yield conn
        finally:
            conn.close()

    def init_db(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT,
                    filepath TEXT,
                    report_date DATE,
                    report_time TEXT,
                    status TEXT,
                    count INTEGER,
                    UNIQUE(filename, report_date, report_time)
                )
            ''')
            
            # جدول اصلی با تمام ستون‌های درخواستی
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS test_rows (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id INTEGER,
                    step TEXT,
                    board TEXT,
                    type TEXT,
                    device TEXT,
                    ideal TEXT,
                    ideal_val REAL,
                    std TEXT,
                    std_val REAL,
                    lc TEXT,
                    ch_plus TEXT,
                    ch_minus TEXT,
                    t_plus TEXT,
                    t_plus_val REAL,
                    t_minus TEXT,
                    t_minus_val REAL,
                    meas TEXT,
                    meas_val REAL,
                    error_pct REAL,
                    result TEXT,
                    FOREIGN KEY (report_id) REFERENCES reports (id) ON DELETE CASCADE
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS app_config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            ''')
            
            # Migration: اضافه کردن ستون‌های جدید اگر از قبل وجود ندارند
            columns_to_add = [
                ("ch_plus", "TEXT"), ("ch_minus", "TEXT"),
                ("t_plus", "TEXT"), ("t_minus", "TEXT"),
                ("std", "TEXT"), ("std_val", "REAL"),
                ("t_plus_val", "REAL"), ("t_minus_val", "REAL"),
                ("board", "TEXT"), ("lc", "TEXT")
            ]
            
            for col, col_type in columns_to_add:
                try:
                    cursor.execute(f"ALTER TABLE test_rows ADD COLUMN {col} {col_type}")
                except sqlite3.OperationalError:
                    pass 

            cursor.execute('CREATE INDEX IF NOT EXISTS idx_reps_dt ON reports(report_date, report_time)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_reps_fname ON reports(filename)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_reps_status ON reports(status)')
            
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_rows_res ON test_rows(result)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_rows_dev ON test_rows(device)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_rows_type ON test_rows(type)')
            conn.commit()

    def set_config(self, key, value):
        try:
            with self.get_connection() as conn:
                conn.execute("INSERT OR REPLACE INTO app_config (key, value) VALUES (?, ?)", (key, str(value)))
                conn.commit()
        except Exception:
            logger.exception("Error setting config")

    def get_config(self, key):
        try:
            with self.get_connection() as conn:
                cursor = conn.execute("SELECT value FROM app_config WHERE key = ?", (key,))
                res = cursor.fetchone()
                return res[0] if res else None
        except Exception:
            logger.exception("Error getting config")
            return None