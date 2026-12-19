"""Service-owned daily collection with a persistent SQLite lease."""

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from threading import Event, Thread

from fastapi import APIRouter, HTTPException

from . import eping, regulations, risk_center, watch, strategy, batches
from .store import db, encode

router = APIRouter(tags=["定时采集"])
INTERVAL = timedelta(days=1)
LEASE = timedelta(minutes=30)
logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc)


def due_at(row):
    if not row:
        return None
    if not row["finished"]:
        return datetime.fromisoformat(row["lease_until"])
    return datetime.fromisoformat(row["started"]) + INTERVAL


def claim(now):
    with db(write=True) as conn:
        previous = conn.execute("SELECT * FROM collection_runs ORDER BY id DESC LIMIT 1").fetchone()
        if previous and due_at(previous) > now:
            return None
        return conn.execute(
            "INSERT INTO collection_runs(started,lease_until,results) VALUES(?,?,'{}')",
            (now.isoformat(), (now + LEASE).isoformat()),
        ).lastrowid


def attempt(job):
    try:
        return job()
    except HTTPException as exc:
        return dict(status="error", error=exc.detail)
    except Exception as exc:
        logger.exception("Project collection stage failed")
        return dict(status="error", error=type(exc).__name__)


def run_project(aid, regulatory=False):
    profile = attempt(lambda: strategy.ensure(aid))
    result = {"strategy": profile["status"]}
    if profile.get("error"):
        result.update(error=profile["error"], analysis="skipped")
    else:
        result["WTO ePing"] = attempt(lambda: eping.check(aid, profile))
        result["watch"] = attempt(lambda: watch.collect(aid, profile))
        if not result["watch"]:
            result["coverage_note"] = "无可用行业订阅，仅覆盖 WTO"

        def analyze():
            state = risk_center.current(aid)
            if not state["candidates"]:
                return dict(status="empty", pending=0)
            report = risk_center.generate(aid)
            state = risk_center.current(aid)
            return dict(
                status="cached" if report["cached"] else "generated",
                report_id=report["report_id"],
                pending=len(state["pending"]),
                notifications=(
                    []
                    if report["cached"]
                    else [
                        dict(
                            title=i["title"],
                            source_id=i["source_id"],
                            base_version=i["draft"]["base_version"],
                        )
                        for i in state["pending"]
                    ]
                ),
            )

        result["analysis"] = attempt(analyze)
    if regulatory and strategy.settings(aid).get("market") == "DE":
        result["regulations"] = attempt(lambda: regulations.refresh(aid))
    return result


@router.post("/assessments/{assessment_id}/monitoring/refresh")
def refresh_project(assessment_id: str):
    strategy.settings(assessment_id)
    return run_project(assessment_id)


@router.get("/assessments/{assessment_id}/monitoring/history")
def history(assessment_id: str):
    with db() as conn:
        strategy.get(conn, assessment_id)
        return [
            dict(dict(r), summary=json.loads(r["summary"]))
            for r in conn.execute(
                "SELECT id,source,started,finished,status,summary FROM monitor_batches WHERE assessment=? ORDER BY id DESC LIMIT 200",
                (assessment_id,),
            )
        ]


def run_due():
    run_id = claim(utcnow())
    if run_id is None:
        return
    results = {"projects": {}}

    def heartbeat():
        with db(write=True) as conn:
            conn.execute(
                "UPDATE collection_runs SET lease_until=? WHERE id=? AND finished IS NULL",
                ((utcnow() + LEASE).isoformat(), run_id),
            )

    done = Event()

    def renew():
        while not done.wait(300):
            heartbeat()

    Thread(target=renew, daemon=True, name="transea-lease").start()
    try:
        for project in risk_center.projects():
            aid = project["id"]
            if not strategy.settings(aid)["enabled"]:
                continue
            results["projects"][aid] = attempt(lambda: run_project(aid, regulatory=True))
            with db(write=True) as conn:
                conn.execute(
                    "UPDATE collection_runs SET results=? WHERE id=?", (encode(results), run_id)
                )
    finally:
        done.set()
    with db(write=True) as conn:
        conn.execute(
            "UPDATE collection_runs SET finished=?,results=? WHERE id=?",
            (utcnow().isoformat(), encode(results), run_id),
        )


def enabled():
    return os.getenv("TRANSEA_AUTO_COLLECT", "1") != "0"


@router.get("/monitor/schedule")
def status():
    with db() as conn:
        row = conn.execute("SELECT * FROM collection_runs ORDER BY id DESC LIMIT 1").fetchone()
    next_run = due_at(row) or utcnow()
    return dict(
        enabled=enabled(),
        interval_seconds=int(INTERVAL.total_seconds()),
        running=bool(row and not row["finished"] and next_run > utcnow()),
        next_check=next_run.isoformat() if enabled() else None,
        last_started=row["started"] if row else None,
        last_finished=row["finished"] if row else None,
        results=json.loads(row["results"]) if row else {},
    )


def loop(stop):
    while not stop.is_set():
        try:
            run_due()
        except Exception:
            logger.exception("Unable to complete scheduled collection")
        stop.wait(60)


@asynccontextmanager
async def lifespan(app):
    if not enabled():
        yield
        return
    stop = Event()
    worker = Thread(target=loop, args=(stop,), daemon=True, name="transea-collector")
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=2)
