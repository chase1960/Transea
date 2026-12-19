"""Immutable source checks and last complete observations scoped to one project."""

import json

from fastapi import HTTPException
from .model_log import timestamp
from .store import db, encode


def latest(conn, aid, source, success=False):
    clause = "AND status='ok'" if success else ""
    return conn.execute(
        f"""SELECT * FROM monitor_batches WHERE assessment=? AND source=? {clause}
        ORDER BY started DESC,id DESC LIMIT 1""",
        (aid, source),
    ).fetchone()


def coverage(conn, aid):
    result = {}
    for row in conn.execute(
        "SELECT DISTINCT source FROM monitor_batches WHERE assessment=?", (aid,)
    ):
        source = row[0]
        last = latest(conn, aid, source)
        good = latest(conn, aid, source, True)
        result[source] = dict(
            **json.loads(last["summary"]),
            status=last["status"],
            checked=last["finished"],
            last_success=good["finished"] if good else None,
        )
    return result


def records(conn, aid, source, since, until):
    # A short manual check replaces only its covered interval. Keep older hits.
    rows = conn.execute(
        """SELECT summary,records FROM monitor_batches
        WHERE assessment=? AND source=? AND status='ok' AND finished>=?
        ORDER BY started DESC,id DESC""",
        (aid, source, since),
    )
    found = {}
    windows = []
    for row in rows:
        summary = json.loads(row["summary"])
        for item in json.loads(row["records"]):
            day = item["published"][:10]
            if since <= day < until and not any(start <= day <= end for start, end in windows):
                found.setdefault(item.get("document_symbol") or item["original_url"], item)
        if summary.get("window_from"):
            windows.append((summary["window_from"], summary["window_to"]))
            if summary["window_from"] <= since and summary["window_to"] >= until:
                break
    return list(found.values())


def collect(aid, source, conditions, fetch):
    start = timestamp()
    status = "ok"
    try:
        summary, items = fetch()
    except Exception as exc:
        reason = exc.detail if isinstance(exc, HTTPException) else type(exc).__name__
        summary, items, status = dict(error=reason), [], "error"
    result = conditions | summary
    with db(write=True) as conn:
        prior = latest(conn, aid, source, True)
        if prior and prior["started"] > start:
            raise HTTPException(409, "已有更新的采集结果")
        if status == "ok":
            old = {
                r.get("document_symbol") or r["original_url"]: r
                for r in (json.loads(prior["records"]) if prior else [])
            }
            added = updated = 0
            for item in items:
                identity = item.get("document_symbol") or item["original_url"]
                added += identity not in old
                updated += identity in old and old[identity] != item
            result.update(
                matched=len(items),
                inserted=added,
                updated=updated,
                unchanged=len(items) - added - updated,
            )
        conn.execute(
            "INSERT INTO monitor_batches(assessment,source,started,finished,status,summary,records) VALUES(?,?,?,?,?,?,?)",
            (aid, source, start, timestamp(), status, encode(result), encode(items)),
        )
    return result | dict(status=status)
