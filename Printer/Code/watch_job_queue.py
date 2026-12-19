"""صف ماندگارِ کارهای پایش پوشه — هر گزارشِ تازه یک ردیف، با امضای فایل.

قواعد (۱.۶۶.۷۸): هر ردیف با رسیدن دوبارهٔ همان فایل و امضای تازه، دوباره در صف
می‌نشیند؛ ردیفِ ``failed`` (چاپِ ناموفق یا فایلِ نیمه‌نوشته) با رسیدن دوبارهٔ فایل
به ``pending`` برمی‌گردد. هیچ تلاش خودکارِ زمان‌بندی‌شده‌ای در کار نیست — مرجع
چاپ فقط رسیدن فایل گزارش از نرم‌افزار ICT است (خواستهٔ صاحب پروژه).
"""
import os
import sqlite3
import uuid
from contextlib import contextmanager


class WatchJobQueue:
    def __init__(self, db_path):
        self.db_path = os.fspath(db_path)
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        with self._connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS watch_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watch_root TEXT NOT NULL,
                path TEXT NOT NULL,
                signature TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN ('pending','running','done','failed','uncertain','dismissed')),
                claim_token TEXT,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(watch_root, path, signature)
            )''')
            db.execute('CREATE INDEX IF NOT EXISTS watch_jobs_state_id ON watch_jobs(state, id)')

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def enqueue(self, watch_root, path, signature):
        """ثبت کار تازه؛ کارِ «ناموفق» با رسیدن دوبارهٔ همان فایل زنده می‌شود.

        ۱.۶۶.۷۸ (خواستهٔ صاحب پروژه): اگر چاپ خطا خورد، فایلِ بعدی باید دوباره
        شانس چاپ داشته باشد؛ پس ردیف ``failed`` به ``pending`` برمی‌گردد (بدون
        تکرار بی‌پایان — فقط وقتی فایل واقعاً دوباره می‌رسد).
        """
        if not all(isinstance(v, str) and v for v in (watch_root, path, signature)):
            raise ValueError('watch_root, path and signature must be non-empty strings')
        with self._connect() as db:
            cur = db.execute(
                "INSERT INTO watch_jobs(watch_root,path,signature,state) "
                "VALUES(?,?,?,'pending') "
                "ON CONFLICT(watch_root,path,signature) DO UPDATE SET "
                "state='pending', claim_token=NULL, detail='', "
                "updated_at=CURRENT_TIMESTAMP "
                "WHERE watch_jobs.state='failed'",
                (watch_root, path, signature))
            return cur.rowcount == 1

    def claim(self):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT * FROM watch_jobs WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
            if row is None:
                return None
            token = uuid.uuid4().hex
            db.execute("UPDATE watch_jobs SET state='running',claim_token=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (token, row['id']))
            job = dict(row)
            job.update(state='running', claim_token=token)
            return job

    def finish(self, job_id, claim_token, state, detail=''):
        if state not in ('done', 'failed'):
            raise ValueError('state must be done or failed')
        with self._connect() as db:
            cur = db.execute('''UPDATE watch_jobs SET state=?, detail=?, claim_token=NULL,
                updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='running' AND claim_token=?''',
                             (state, str(detail or ''), job_id, claim_token))
            return cur.rowcount == 1

    def recover_interrupted(self, policy='manual'):
        """Recover after exclusive ownership is acquired; never while another worker is active.

        Automatic recovery retries uncertain jobs, with an explicit duplicate-print risk.
        Manual recovery never replays a job without an operator decision.
        """
        if policy not in ('auto', 'manual'):
            raise ValueError('policy must be auto or manual')
        with self._connect() as db:
            if policy == 'auto':
                cur = db.execute("""UPDATE watch_jobs SET state='pending',claim_token=NULL,
                    updated_at=CURRENT_TIMESTAMP WHERE state IN ('running','uncertain')""")
            else:
                cur = db.execute("""UPDATE watch_jobs SET state='uncertain',claim_token=NULL,
                    updated_at=CURRENT_TIMESTAMP WHERE state='running'""")
            return cur.rowcount

    def list_uncertain(self):
        with self._connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM watch_jobs WHERE state='uncertain' ORDER BY id")]

    def counts(self):
        """شمار هر حالت برای نمایش وضعیت (کارت پایش و تست‌ها)."""
        out = {state: 0 for state in
               ('pending', 'running', 'done', 'failed', 'uncertain', 'dismissed')}
        with self._connect() as db:
            rows = db.execute(
                "SELECT state, COUNT(*) AS n FROM watch_jobs GROUP BY state").fetchall()
        out.update({row['state']: row['n'] for row in rows})
        return out

    def resolve_uncertain(self, job_id, retry=False):
        with self._connect() as db:
            cur = db.execute('''UPDATE watch_jobs SET state=?,claim_token=NULL,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND state='uncertain' ''', ('pending' if retry else 'dismissed', job_id))
            return cur.rowcount == 1
