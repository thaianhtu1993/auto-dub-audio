"""Transactional single-job queue and persistent status snapshots."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Iterator
from uuid import uuid4


_ACTIVE = "SELECT id FROM jobs WHERE state IN ('queued','running','paused','interrupted')"


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT DEFAULT 'queued',
                stage TEXT DEFAULT 'queued', done INTEGER DEFAULT 0, total INTEGER DEFAULT 0,
                error TEXT, result TEXT, seq INTEGER DEFAULT 1, pending TEXT)""")

    @contextmanager
    def _transaction(self, write: bool = True) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def active(self) -> str | None:
        with self._transaction(False) as db:
            row = db.execute(_ACTIVE).fetchone()
            return row[0] if row else None

    def submit(self, payload: dict) -> str:
        with self._transaction() as db:
            active = db.execute(_ACTIVE).fetchone()
            if active:
                raise ValueError(f"Active job {active[0]}")
            job = uuid4().hex
            db.execute("INSERT INTO jobs(id,payload) VALUES(?,?)",
                       (job, json.dumps(payload, allow_nan=False)))
            return job

    def claim(self) -> str | None:
        with self._transaction() as db:
            row = db.execute("""UPDATE jobs SET state='running',seq=seq+1
                WHERE id=(SELECT id FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1)
                AND NOT EXISTS (SELECT 1 FROM jobs WHERE state='running') RETURNING id""").fetchone()
            return row[0] if row else None

    def get(self, job: str) -> dict:
        with self._transaction(False) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
            if not row:
                raise ValueError("Unknown job")
            data = dict(row)
            data.pop("pending")
            data["payload"] = json.loads(data["payload"])
            if data["result"] is not None:
                data["result"] = json.loads(data["result"])
            return data

    def command(self, job: str, action: str) -> None:
        transitions = {
            "pause": (("queued", "running"), "paused"),
            "resume": (("paused", "interrupted"), "queued"),
            "cancel": (("queued", "running", "paused", "interrupted"), "cancelled"),
        }
        if action not in transitions:
            raise ValueError("Unknown action")
        allowed, target = transitions[action]
        with self._transaction() as db:
            row = db.execute("SELECT state,pending FROM jobs WHERE id=?", (job,)).fetchone()
            if not row or row[0] not in allowed or row[1] == "cancelled":
                raise ValueError(f"Cannot {action} job {job}")
            # Keep the slot occupied until the running stage releases its files.
            column = "pending" if row[0] == "running" else "state"
            db.execute(f"UPDATE jobs SET {column}=?,seq=seq+1 WHERE id=?", (target, job))

    def recover(self) -> None:
        with self._transaction() as db:
            db.execute("""UPDATE jobs SET state=COALESCE(pending,'interrupted'),
                          pending=NULL,seq=seq+1 WHERE state='running'""")

    def checkpoint(self, job: str, stage: str, done: int, total: int) -> bool:
        with self._transaction() as db:
            row = db.execute("""UPDATE jobs SET stage=?,done=?,total=?,seq=seq+1,
                state=COALESCE(pending,state),pending=NULL
                WHERE id=? AND state='running' RETURNING state""",
                (stage, done, total, job)).fetchone()
            return bool(row and row[0] == "running")

    def finish(self, job: str, result: dict | None = None, error: str | None = None) -> None:
        state = "failed" if error is not None else "completed"
        if result and result.get("issues"):
            state = "review"
        # A completed publication wins over commands arriving after the last checkpoint.
        with self._transaction() as db:
            db.execute("""UPDATE jobs SET state=?,result=?,error=?,pending=NULL,seq=seq+1
                          WHERE id=? AND state='running'""",
                       (state,
                        json.dumps(result) if result is not None else None, error, job))
