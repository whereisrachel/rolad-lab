"""Single-use example ledger. Freshness and capacity apply before a row can earn an update."""

import hashlib
import json
import sqlite3
import time


def key(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Ledger:
    def __init__(self, file, version, capacity=50000, ttl=86400):
        if capacity < 1 or ttl <= 0:
            raise ValueError("invalid retention")
        self.version = key(version)
        self.capacity = capacity
        self.ttl = ttl
        self.db = sqlite3.connect(file, timeout=10)
        self.db.execute("""CREATE TABLE IF NOT EXISTS examples(
            id TEXT PRIMARY KEY, version TEXT NOT NULL, created INTEGER NOT NULL,
            payload TEXT, status TEXT NOT NULL)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS fresh ON examples(version,status,created,id)")
        self.db.execute("CREATE TABLE IF NOT EXISTS watermark(version TEXT PRIMARY KEY, stamp INTEGER)")

    def ingest(self, version, rows, now=None):
        now = int(time.time()) if now is None else now
        if key(version) != self.version:
            raise ValueError("incompatible example schema or assets")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT stamp FROM watermark WHERE version=?", (self.version,)
            ).fetchone()
            for row in rows:
                if not all(k in row for k in ("origin", "created", "data")):
                    raise ValueError("untagged data")
                stamp = row["created"]
                if type(stamp) != int or stamp > now or stamp < now - self.ttl:
                    raise ValueError("stale or future row")
                if prior and stamp < prior[0]:
                    continue
                ident = key([self.version, row["origin"]])
                self.db.execute(
                    "INSERT OR IGNORE INTO examples VALUES(?,?,?,?,'ready')",
                    (ident, self.version, stamp, json.dumps(row["data"], allow_nan=False)),
                )
            self.trim(now)

    def trim(self, now):
        self.db.execute(
            """UPDATE examples SET payload=NULL,status='expired' WHERE version=? AND status='ready'
            AND (created<? OR id NOT IN (SELECT id FROM examples WHERE version=? AND status='ready'
            ORDER BY created DESC,id DESC LIMIT ?))""",
            (self.version, now - self.ttl, self.version, self.capacity),
        )

    def take(self, n, now=None):
        if n <= 0:
            raise ValueError("invalid count")
        now = int(time.time()) if now is None else now
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.trim(now)
            rows = self.db.execute(
                """SELECT id,payload,created FROM examples WHERE version=? AND status='ready'
                                  ORDER BY created,id LIMIT ?""",
                (self.version, n),
            ).fetchall()
            # Reserve before training. Crashes may drop a batch, never replay it.
            self.db.executemany(
                "UPDATE examples SET payload=NULL,status='reserved' WHERE id=?",
                [(i,) for i, _, _ in rows],
            )
            if rows:
                self.db.execute(
                    "INSERT OR REPLACE INTO watermark VALUES(?,?)", (self.version, rows[-1][2])
                )
        return [(i, json.loads(v)) for i, v, _ in rows]

    def counts(self):
        return dict(
            self.db.execute(
                "SELECT status,count(*) FROM examples WHERE version=? GROUP BY status", (self.version,)
            )
        )

    def close(self):
        self.db.close()
