"""Persistent queue primitives for future report processing.

This component is not connected to the production watcher yet. A running job is
never automatically retried after a crash: the printer may already have received
it. An operator must resolve the uncertain state explicitly.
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
        if not all(isinstance(v, str) and v for v in (watch_root, path, signature)):
            raise ValueError('watch_root, path and signature must be non-empty strings')
        with self._connect() as db:
            cur = db.execute('''INSERT INTO watch_jobs(watch_root,path,signature,state)
                VALUES(?,?,?,'pending') ON CONFLICT(watch_root,path,signature) DO NOTHING''',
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

    def recover_interrupted(self):
        """Call only after acquiring exclusive ownership, not while a worker runs."""
        with self._connect() as db:
            cur = db.execute("""UPDATE watch_jobs SET state='uncertain',claim_token=NULL,
                updated_at=CURRENT_TIMESTAMP WHERE state='running'""")
            return cur.rowcount

    def list_uncertain(self):
        with self._connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM watch_jobs WHERE state='uncertain' ORDER BY id")]

    def resolve_uncertain(self, job_id, retry=False):
        with self._connect() as db:
            cur = db.execute('''UPDATE watch_jobs SET state=?,claim_token=NULL,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND state='uncertain' ''', ('pending' if retry else 'dismissed', job_id))
            return cur.rowcount == 1
