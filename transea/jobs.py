"""Durable work queue for simulations, approved messages, and media rendering."""
import json
import logging
import os
import subprocess
import sys
import time
from uuid import uuid4

from fastapi import HTTPException

from engineering.domain import ROOT
from . import connectors, feedback
from .store import database_path, db, get, update

log = logging.getLogger(__name__)
SIM_TIMEOUT = 480
LEASE_SECONDS = 510
MESSAGE_LEASE = 60
MEDIA_LEASE = 90
MAX_SIM_ATTEMPTS = 2
MAX_STATUS_CHECKS = 4


def enqueue(conn, id_, company, kind, payload, now):
    conn.execute("""INSERT INTO jobs(id, company, kind, payload, state, available, created, updated)
                    VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)""",
                 (id_, company, kind, json.dumps(payload, ensure_ascii=False), now, now, now))


READY_JOB = """
    SELECT * FROM jobs
    WHERE ((state='queued' AND available<=?) OR (state='working' AND lease_until<=?))
      AND (? IS NULL OR id=?) AND (? IS NULL OR kind=?)
    ORDER BY CASE WHEN state='working' THEN lease_until ELSE available END, created, id
    LIMIT 1
"""


def recover_media():
    """Queue pre-upgrade approvals left processing by the old synchronous renderer."""
    now = time.time()
    with db(write=True) as conn:
        rows = conn.execute("""SELECT r.id,r.company,r.payload FROM records r
                               WHERE r.kind='approval' AND json_extract(r.payload,'$.status')='processing'
                                 AND json_extract(r.payload,'$.kind') IN ('image','video')
                                 AND NOT EXISTS (SELECT 1 FROM jobs WHERE id=r.id)""")
        for row in rows.fetchall():
            enqueue(conn, row["id"], row["company"], "media", json.loads(row["payload"]), now)


def claim_job(job_id=None, now=None, kind=None):
    now = time.time() if now is None else now
    parameters = (now, now, job_id, job_id, kind, kind)
    # Idle workers should not acquire a SQLite write lock every second.
    with db() as conn:
        if conn.execute(READY_JOB, parameters).fetchone() is None:
            return None
    with db(write=True) as conn:
        row = conn.execute(READY_JOB, parameters).fetchone()
        if row is None:
            return None
        recovering = row["state"] == "working" or row["recovery_checks"] > 0
        token = uuid4().hex
        kind = row["kind"]
        # A previously claimed message only does receipt reconciliation.
        dispatch = kind == "message" and not recovering
        attempts = row["attempts"] + int(dispatch or kind in {"simulation", "media"})
        lease = {"simulation": LEASE_SECONDS, "message": MESSAGE_LEASE, "media": MEDIA_LEASE}[kind]
        conn.execute("""UPDATE jobs SET state='working', claim=?, attempts=?, lease_until=?, updated=?
                        WHERE id=?""",
                     (token, attempts, now + lease,
                      now, row["id"]))
        job = dict(row) | {"claim": token, "attempts": attempts, "recovering": recovering}
        if kind == "simulation":
            record = get(conn, row["id"], row["company"], "simulation")
            if record:
                record.update(status="running", queue_state="working", attempt=attempts)
                update(conn, row["id"], record)
        return job


def simulate(job):
    root = database_path().parent / "simulations" / job["id"]
    if job["attempts"] > 1:
        # A worker can write the report and stop before acknowledging its lease.
        prior = root / str(job["attempts"] - 1) / "result.json"
        try:
            ready = json.loads(prior.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ready = None
        if (isinstance(ready, dict) and ready.get("status") in {"complete", "partial_failure", "failed"}
                and ready.get("market") == json.loads(job["payload"])["market"]):
            return {"status": ready["status"], "result": ready}
    if job["attempts"] > MAX_SIM_ATTEMPTS:
        return {"status": "interrupted", "detail": "模拟恢复次数已用尽"}
    # Stable experiment ID and separate directories prevent stale workers overwriting new attempts.
    folder = root / str(job["attempts"])
    try:
        folder.mkdir(parents=True, exist_ok=True)
        input_file = folder / "input.json"
        output_file = folder / "result.json"
        input_file.write_text(job["payload"], encoding="utf-8")
        with (folder / "worker.log").open("wb") as log_stream:
            subprocess.run([sys.executable, "-m", "transea.simulation_worker", str(input_file.resolve()),
                            str(output_file.resolve())], cwd=ROOT, stdout=log_stream,
                           stderr=subprocess.STDOUT, check=True, timeout=SIM_TIMEOUT)
        result = json.loads(output_file.read_text(encoding="utf-8"))
        return {"status": result["status"], "result": result}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "detail": "模拟超时"}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return {"status": "failed", "detail": "请检查 TinyTroupe 依赖、模型凭据和本地任务日志"}


def message(job):
    data = json.loads(job["payload"])
    try:
        if job["recovering"]:
            return connectors.message_status(job["id"])
        return connectors.dispatch(data)
    except HTTPException:
        # A failed transport may have delivered the message before losing the response.
        return {"status": "unknown", "detail": "渠道发送结果待核对"}
    except Exception:
        log.exception("Message job failed")
        return {"status": "unknown", "detail": "渠道发送结果待核对"}


def render_media(job):
    action = json.loads(job["payload"])
    folder = database_path().parent / "media" / job["id"]
    name = "frame-0.png" if action["kind"] == "image" else "campaign.mp4"
    # Both encoders rename completed artifacts atomically. Recover an already rendered file.
    prior = folder / str(job["attempts"] - 1) / name
    if job["attempts"] > 1 and prior.is_file():
        return {"status": "generated", "filename": name, "artifact": f"{job['attempts'] - 1}/{name}"}
    if job["attempts"] > 2:
        return {"status": "failed", "detail": "素材恢复次数已用尽，请重新生成"}
    try:
        result = connectors.media(action, folder / str(job["attempts"]))
        return result | {"artifact": f"{job['attempts']}/{result['filename']}"}
    except HTTPException as exc:
        return {"status": "failed", "detail": exc.detail}
    except Exception:
        log.exception("Approved media job failed")
        return {"status": "failed", "detail": "素材生成失败，请查看本地服务日志"}


def finish(job, result):
    now = time.time()
    with db(write=True) as conn:
        row = conn.execute("SELECT claim FROM jobs WHERE id=?", (job["id"],)).fetchone()
        if not row or row["claim"] != job["claim"]:
            return
        kind = job["kind"]
        record_kind = "simulation" if kind == "simulation" else "approval"
        record = get(conn, job["id"], job["company"], record_kind)
        if record is None:
            conn.execute("UPDATE jobs SET state='done', claim=NULL, lease_until=NULL, updated=? WHERE id=?",
                         (now, job["id"]))
            return
        if kind == "simulation" and result["status"] == "timeout" and job["attempts"] < MAX_SIM_ATTEMPTS:
            conn.execute("""UPDATE jobs SET state='queued', available=?, claim=NULL, lease_until=NULL, updated=?
                            WHERE id=?""", (now + 15, now, job["id"]))
            record.update(status="running", queue_state="retrying")
            update(conn, job["id"], record)
            return
        if kind == "simulation" and result["status"] == "timeout":
            result["status"] = "failed"
        if kind == "message" and result["status"] == "not_received":
            if job["attempts"] == 1 and os.getenv("TRANSEA_MESSAGE_REPLAY_ON_NOT_FOUND") == "1":
                # The provider authoritatively found no send. Replay the same authorized request once.
                conn.execute("""UPDATE jobs SET state='queued', available=?, claim=NULL, lease_until=NULL,
                                updated=?, recovery_checks=0 WHERE id=?""", (now, now, job["id"]))
                record.update(status="processing", delivery_state="queued_after_confirmed_nonreceipt")
                update(conn, job["id"], record)
                return
            result = {"status": "failed", "detail": "渠道确认未收到发送请求"}
        if kind == "message" and result["status"] == "unknown":
            checks = job["recovery_checks"] + int(job["recovering"])
            if os.getenv("TRANSEA_MESSAGE_STATUS_URL") and checks < MAX_STATUS_CHECKS:
                conn.execute("""UPDATE jobs SET state='queued', available=?, claim=NULL, lease_until=NULL,
                                updated=?, recovery_checks=? WHERE id=?""",
                             (now + 15 * (2 ** checks), now, max(1, checks), job["id"]))
                # Keep the approval claimed so no competing approval can send to the same contact.
                record.update(status="processing", delivery_state="reconciling", detail=result.get("detail"))
                update(conn, job["id"], record)
                return
            result = {"status": "needs_review", "detail": "请按授权 ID 与渠道对账"}
        if result["status"] == "sent":
            feedback.record_outreach(conn, job["company"], record, result["receipt"], now)
        if result["status"] == "sent" and record.get("kind") == "followup":
            contact = get(conn, record["contact_id"], job["company"], "contact")
            if contact and contact["updated"] == record["contact_updated"]:
                from datetime import datetime, timezone
                contact.update(last_contact=datetime.now(timezone.utc).isoformat(), updated=now)
                update(conn, contact["id"], contact)
        record.pop("queue_state", None)
        record.pop("delivery_state", None)
        record.pop("detail", None)
        record.update(result)
        update(conn, job["id"], record)
        conn.execute("""UPDATE jobs SET state='done', claim=NULL, lease_until=NULL, updated=?
                        WHERE id=?""", (now, job["id"]))


def run_one(job_id=None, kind=None):
    job = claim_job(job_id, kind=kind)
    if not job:
        return False
    execute = {"simulation": simulate, "message": message, "media": render_media}[job["kind"]]
    result = execute(job)
    finish(job, result)
    return True


def run_loop(stop, kind=None):
    while not stop.is_set():
        try:
            if not run_one(kind=kind):
                stop.wait(1)
        except Exception:
            log.exception("Queue worker failed")
            stop.wait(3)
