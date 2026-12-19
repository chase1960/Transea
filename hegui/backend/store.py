import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS assessments (
 id TEXT PRIMARY KEY, parent TEXT REFERENCES assessments(id), created TEXT NOT NULL,
 product TEXT NOT NULL, evaluation TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS monitoring (
 assessment TEXT PRIMARY KEY REFERENCES assessments(id), enabled INTEGER NOT NULL,
 profile TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS monitor_batches (
 id INTEGER PRIMARY KEY, assessment TEXT NOT NULL REFERENCES assessments(id),
 source TEXT NOT NULL, started TEXT NOT NULL, finished TEXT NOT NULL,
 status TEXT NOT NULL, summary TEXT NOT NULL, records TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS batches_by_project ON monitor_batches(assessment,source,id);
CREATE TABLE IF NOT EXISTS versions (
 assessment TEXT NOT NULL REFERENCES assessments(id), number INTEGER NOT NULL,
 created TEXT NOT NULL, reason TEXT NOT NULL, event_id INTEGER, plan TEXT NOT NULL,
 PRIMARY KEY (assessment,number));
CREATE TABLE IF NOT EXISTS replays (
 id INTEGER PRIMARY KEY, assessment TEXT NOT NULL REFERENCES assessments(id),
 created TEXT NOT NULL, scenario TEXT NOT NULL, request TEXT NOT NULL, outcome TEXT NOT NULL,
 request_key TEXT, UNIQUE (assessment,request_key));
CREATE INDEX IF NOT EXISTS replay_history ON replays(assessment,id);
CREATE TABLE IF NOT EXISTS eping_notifications (
 id TEXT PRIMARY KEY, symbol TEXT NOT NULL, distributed TEXT NOT NULL,
 payload TEXT NOT NULL, last_changed TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS eping_distribution ON eping_notifications(distributed DESC,id);
CREATE TABLE IF NOT EXISTS eping_sync (
 source TEXT PRIMARY KEY, started TEXT NOT NULL, completed TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watch_versions (
 original_url TEXT NOT NULL, revision INTEGER NOT NULL, observed TEXT NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(original_url,revision));
CREATE TABLE IF NOT EXISTS watch_mentions (
 url TEXT PRIMARY KEY, original_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watch_checks (
 source TEXT PRIMARY KEY, checked_at TEXT NOT NULL, last_success TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS model_calls (
 id INTEGER PRIMARY KEY, assessment TEXT, purpose TEXT NOT NULL, started TEXT NOT NULL,
 finished TEXT, model TEXT, endpoint TEXT, status TEXT NOT NULL, http_status INTEGER,
 sources TEXT NOT NULL, request TEXT, response TEXT, usage TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS calls_by_project ON model_calls(assessment,id);
CREATE TABLE IF NOT EXISTS risk_reports (
 id INTEGER PRIMARY KEY, assessment TEXT NOT NULL REFERENCES assessments(id),
 fingerprint TEXT NOT NULL, created TEXT NOT NULL, payload TEXT NOT NULL,
 UNIQUE(assessment,fingerprint));
CREATE TABLE IF NOT EXISTS collection_runs (
 id INTEGER PRIMARY KEY, started TEXT NOT NULL, lease_until TEXT NOT NULL,
 finished TEXT, results TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plan_decisions (
 id INTEGER PRIMARY KEY, assessment TEXT NOT NULL REFERENCES assessments(id),
 created TEXT NOT NULL, report_id INTEGER REFERENCES risk_reports(id), source_id TEXT,
 evidence_key TEXT, action TEXT NOT NULL, reason TEXT NOT NULL, base_version INTEGER NOT NULL,
 result_version INTEGER NOT NULL, restored_from INTEGER, title TEXT, url TEXT);
CREATE INDEX IF NOT EXISTS decisions_by_project ON plan_decisions(assessment,id);
CREATE TABLE IF NOT EXISTS task_completion (
 assessment TEXT NOT NULL, version INTEGER NOT NULL, task TEXT NOT NULL, completed TEXT NOT NULL,
 PRIMARY KEY(assessment,version,task),
 FOREIGN KEY(assessment,version) REFERENCES versions(assessment,number));
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def db(*, write=False):
    path = Path(os.environ.get("TRANSEA_DB", Path(__file__).with_name("data") / "transea.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    finally:
        conn.close()
