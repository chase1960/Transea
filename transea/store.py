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
CREATE TABLE IF NOT EXISTS request_keys (
    company TEXT NOT NULL, scope TEXT NOT NULL, request_key TEXT NOT NULL,
    fingerprint TEXT NOT NULL, resource TEXT NOT NULL REFERENCES records(id),
    PRIMARY KEY(company, scope, request_key)
) WITHOUT ROWID;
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
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
    state TEXT NOT NULL, available REAL NOT NULL, lease_until REAL, claim TEXT,
    attempts INTEGER NOT NULL DEFAULT 0, recovery_checks INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS runnable_jobs ON jobs(state, available, lease_until);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_simulation ON jobs(company)
    WHERE kind='simulation' AND state IN ('queued', 'working');
CREATE TABLE IF NOT EXISTS node_waits (
    id INTEGER PRIMARY KEY, node TEXT NOT NULL REFERENCES nodes(id), reason TEXT NOT NULL,
    started REAL NOT NULL, ended REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_wait ON node_waits(node) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS feedback (
    company TEXT NOT NULL, event_id TEXT NOT NULL, market TEXT NOT NULL, kind TEXT NOT NULL,
    occurred REAL NOT NULL, contact TEXT, lead TEXT, order_id TEXT,
    experiment TEXT, offer TEXT, evidence TEXT NOT NULL, actor TEXT NOT NULL,
    PRIMARY KEY(company, event_id)
);
CREATE INDEX IF NOT EXISTS feedback_market ON feedback(company, market, occurred);
CREATE INDEX IF NOT EXISTS feedback_lead ON feedback(company, lead, occurred);
CREATE INDEX IF NOT EXISTS feedback_offer ON feedback(company, experiment, offer, contact, occurred);
"""

# Each migration is safe to run against an existing local workbook or a new database.
NODE_COLUMNS = {
    "clock": "TEXT NOT NULL DEFAULT 'elapsed'",
    "zone": "TEXT NOT NULL DEFAULT 'UTC'",
    "baseline_seconds": "REAL",
    "baseline_samples": "INTEGER",
    "baseline_method": "TEXT",
    "baseline_at": "REAL",
    "due_at": "REAL",
    "next_check": "REAL",
    "service_seconds": "REAL",
}


def database_path():
    return Path(os.getenv("TRANSEA_PLATFORM_DB", str(ROOT / "var/platform.sqlite3")))


def initialize():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
    with db(write=True) as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(nodes)")}
        for name, definition in NODE_COLUMNS.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE nodes ADD COLUMN {name} {definition}")
        conn.execute("""CREATE INDEX IF NOT EXISTS due_reminders ON nodes(next_check)
                        WHERE started IS NOT NULL AND finished IS NULL""")
        conn.execute("""UPDATE nodes SET next_check=0
                        WHERE started IS NOT NULL AND finished IS NULL
                        AND baseline_at IS NULL AND next_check IS NULL
                        AND NOT EXISTS (SELECT 1 FROM node_waits w WHERE w.node=nodes.id AND w.ended IS NULL)""")
        # Historical imports or manual repairs that change a start invalidate its snapshot.
        conn.execute("""CREATE TRIGGER IF NOT EXISTS reschedule_changed_start AFTER UPDATE OF started ON nodes
                        WHEN NEW.started IS NOT OLD.started AND NEW.started IS NOT NULL AND NEW.finished IS NULL
                        BEGIN
                            UPDATE nodes SET next_check=0, baseline_at=NULL WHERE id=NEW.id;
                        END""")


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
