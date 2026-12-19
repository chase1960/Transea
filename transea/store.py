"""SQLite persistence for platform records and workflow coordination."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from engineering.domain import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, kind TEXT NOT NULL,
    payload TEXT NOT NULL, created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS record_listing ON records(company, kind, created);
CREATE TABLE IF NOT EXISTS nodes (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, project TEXT NOT NULL, stage TEXT NOT NULL,
    owner TEXT NOT NULL, started REAL, finished REAL, fallback REAL NOT NULL,
    factor REAL NOT NULL, cooldown REAL NOT NULL, ordinal INTEGER NOT NULL,
    UNIQUE(project, stage)
);
CREATE INDEX IF NOT EXISTS stage_history ON nodes(company, stage, finished);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY, node TEXT NOT NULL REFERENCES nodes(id), company TEXT NOT NULL,
    owner TEXT NOT NULL, message TEXT NOT NULL, created REAL NOT NULL, read_at REAL
);
CREATE INDEX IF NOT EXISTS reminder_node ON notifications(node, created);
CREATE INDEX IF NOT EXISTS reminder_owner ON notifications(company, owner, read_at);
"""

def database_path():
    return Path(os.getenv("TRANSEA_PLATFORM_DB", str(ROOT / "var/platform.sqlite3")))


def initialize():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)


@contextmanager
def db(write=False):
    conn = sqlite3.connect(database_path(), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def save(conn, id_, company, kind, payload, now):
    conn.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?)",
                 (id_, company, kind, json.dumps(payload, ensure_ascii=False, allow_nan=False), now))
    return payload


def update(conn, id_, payload):
    conn.execute("UPDATE records SET payload=? WHERE id=?",
                 (json.dumps(payload, ensure_ascii=False, allow_nan=False), id_))


def get(conn, id_, company, kind):
    row = conn.execute("SELECT payload FROM records WHERE id=? AND company=? AND kind=?",
                       (id_, company, kind)).fetchone()
    return json.loads(row["payload"]) if row else None


def listing(conn, company, kind, limit=100):
    rows = conn.execute(
        "SELECT payload FROM records WHERE company=? AND kind=? ORDER BY created DESC LIMIT ?",
        (company, kind, limit)
    )
    return [json.loads(row["payload"]) for row in rows]
