from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

LEASE = 120
ATTEMPTS = 3


def state_directory() -> Path:
    value = os.getenv("PRIVACYGUARD_STATE_DIR")
    return Path(value) if value else Path(__file__).resolve().parents[3] / ".privacyguard"


class ScanJobs:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connection() as db:
            db.executescript("""
                create table if not exists jobs (
                  id text primary key, owner text not null, payload text not null,
                  state text not null, due real not null, interval_seconds integer not null,
                  attempts integer not null default 0, scan_id text, lease_until real
                );
                create index if not exists jobs_due on jobs (state, due);
                create table if not exists history (
                  job_id text not null references jobs(id) on delete cascade,
                  scan_id text primary key, finished real not null,
                  content_hash text not null, changed integer not null
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.execute("pragma foreign_keys=on")
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def enqueue(self, job_id, owner, ciphertext, interval):
        with self.connection() as db:
            db.execute("insert into jobs (id, owner, payload, state, due, interval_seconds) values (?, ?, ?, 'queued', ?, ?)",
                       (job_id, owner, ciphertext, time.time(), interval))

    def claim(self):
        now = time.time()
        with self.connection() as db:
            db.execute("begin immediate")
            db.execute("update jobs set state='failed', lease_until=null where state='running' and lease_until<=? and attempts>=?", (now, ATTEMPTS))
            row = db.execute("select * from jobs where (state='queued' and due<=?) or (state='running' and lease_until<=?) order by due limit 1", (now, now)).fetchone()
            if not row:
                return None
            entry = dict(row)
            entry.update(state="running", scan_id=row["scan_id"] or str(uuid4()), lease_until=now + LEASE, attempts=row["attempts"] + 1)
            db.execute("update jobs set state=:state, scan_id=:scan_id, lease_until=:lease_until, attempts=:attempts where id=:id", entry)
            return entry

    def own_lease(self, db, entry):
        return db.execute("select 1 from jobs where id=? and state='running' and attempts=? and scan_id=?",
                          (entry["id"], entry["attempts"], entry["scan_id"])).fetchone() is not None

    def renew(self, entry):
        with self.connection() as db:
            return db.execute("update jobs set lease_until=? where id=? and state='running' and attempts=? and scan_id=?",
                              (time.time() + LEASE, entry["id"], entry["attempts"], entry["scan_id"])).rowcount == 1

    def finish(self, entry, content_hash=None, retry=True):
        now = time.time()
        with self.connection() as db:
            db.execute("begin immediate")
            if not self.own_lease(db, entry):
                return
            if content_hash is not None:
                previous = db.execute("select content_hash from history where job_id=? order by finished desc limit 1", (entry["id"],)).fetchone()
                db.execute("insert into history values (?, ?, ?, ?, ?)",
                           (entry["id"], entry["scan_id"], now, content_hash, int(bool(previous and previous[0] != content_hash))))
                repeat = entry["interval_seconds"] > 0
                db.execute("update jobs set state=?, due=?, attempts=0, scan_id=null, lease_until=null where id=?",
                           ("queued" if repeat else "complete", now + entry["interval_seconds"], entry["id"]))
            else:
                again = retry and entry["attempts"] < ATTEMPTS
                db.execute("update jobs set state=?, due=?, lease_until=null where id=?",
                           ("queued" if again else "failed", now + 30 * 2 ** (entry["attempts"] - 1), entry["id"]))

    def list(self, owner):
        with self.connection() as db:
            jobs = [dict(row) for row in db.execute("select id, state, due, attempts, interval_seconds from jobs where owner=? order by due", (owner,))]
            history = [dict(row) for row in db.execute("select history.job_id, history.scan_id, finished, changed from history join jobs on jobs.id=job_id where owner=? order by finished desc", (owner,))]
        return {"jobs": jobs, "history": history}

    def cancel(self, job_id, owner):
        with self.connection() as db:
            return db.execute("update jobs set state='canceled', payload='', lease_until=null where id=? and owner=?", (job_id, owner)).rowcount == 1

    def purge(self, owner):
        with self.connection() as db:
            db.execute("delete from jobs where owner=?", (owner,))
