"""Host-owned SQLite ledger. Serial transactions reserve each external operation once."""

from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .models import Refused, Scope, canonical


class Store:
    def __init__(self, path: Path):
        self.path = path
        with self.transaction() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, scope TEXT NOT NULL, diff TEXT NOT NULL,
                state TEXT NOT NULL, decision TEXT, signature TEXT, expires INTEGER,
                result TEXT, error TEXT, evidence TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS credentials (
                id TEXT PRIMARY KEY, public_key BLOB NOT NULL, counter INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS consumed (
                nonce TEXT PRIMARY KEY, expires INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL,
                time INTEGER NOT NULL, event TEXT NOT NULL, payload TEXT NOT NULL);
            """)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def event(db, request_id: str, now: int, event: str, payload: dict):
        db.execute("INSERT INTO events(request_id,time,event,payload) VALUES(?,?,?,?)",
                   (request_id, now, event, canonical(payload).decode()))

    def put(self, request_id: str, scope: Scope, diff: str, now: int, evidence: dict):
        with self.transaction() as db:
            db.execute("INSERT INTO requests(id,scope,diff,state,evidence) VALUES(?,?,?,?,?)",
                       (request_id, scope.model_dump_json(), diff, "pending",
                        canonical(evidence).decode()))
            self.event(db, request_id, now, "prepared", {})

    def get(self, request_id: str) -> dict:
        with self.transaction() as db:
            row = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            if row is None:
                raise Refused("request_unknown")
            result = dict(row)
            result["scope"] = json.loads(result["scope"])
            for field in ("decision", "result"):
                if result[field]:
                    result[field] = json.loads(result[field])
            return result

    def claim(self, request_id: str, now: int, credential: tuple[str, str]) -> dict:
        with self.transaction() as db:
            row = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            if row is None or row["state"] != "approved":
                raise Refused("not_approved_or_already_dispatched")
            if row["expires"] <= now:
                raise Refused("approval_expired")
            keys = db.execute("SELECT id,public_key FROM credentials").fetchall()
            if not any((hashlib.sha256(base64.urlsafe_b64decode(c["id"] + "=" * (-len(c["id"]) % 4))).hexdigest(),
                        hashlib.sha256(c["public_key"]).hexdigest()) == credential for c in keys):
                raise Refused("approving_credential_revoked")
            # Single repository, serial merges, including uncertain outcomes after a crash.
            if db.execute("SELECT 1 FROM requests WHERE state='dispatched'").fetchone():
                raise Refused("merge_result_pending")
            db.execute("UPDATE requests SET state='dispatched' WHERE id=?", (request_id,))
            self.event(db, request_id, now, "dispatched", {})
            return dict(row)

    def finish(self, request_id: str, now: int, state: str, result: dict):
        if state not in {"merged", "failed", "invalidated"}:
            raise ValueError("invalid terminal state")
        with self.transaction() as db:
            done = db.execute("UPDATE requests SET state=?,result=? WHERE id=? AND state='dispatched'",
                              (state, canonical(result).decode(), request_id))
            # The audit trail records a transition only when one happened.
            if done.rowcount != 1:
                raise Refused("not_dispatched")
            self.event(db, request_id, now, state, result)

    def dispatched(self) -> list[tuple[str, int]]:
        """Every reserved request without a recorded outcome, with its dispatch time."""
        with self.transaction() as db:
            rows = db.execute(
                "SELECT r.id AS id, MAX(e.time) AS time FROM requests r JOIN events e "
                "ON e.request_id=r.id AND e.event='dispatched' WHERE r.state='dispatched' "
                "GROUP BY r.id").fetchall()
            return [(row["id"], row["time"]) for row in rows]
