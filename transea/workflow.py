"""Project handoffs, frozen SLA baselines and indexed reminder scheduling."""
import time
from uuid import uuid4

from fastapi import HTTPException

from . import sla
from .store import db, save

STAGES = (
    ("discovery", "市场调研", "增长负责人", 24),
    ("compliance", "合规复核", "合规负责人", 48),
    ("sales", "需求确认", "销售负责人", 24),
    ("purchase", "采购与排产", "供应链负责人", 72),
    ("delivery", "交付确认", "物流负责人", 48),
)
STAGE_NAMES = {stage: label for stage, label, _, _ in STAGES}
BASELINE_WINDOW = 90 * 86400
BASELINE_LIMIT = 60


def create(company, title, owners, factor, cooldown_hours, clock="elapsed", zone="UTC"):
    with db(write=True) as conn:
        return create_in_transaction(conn, company, title, owners, factor, cooldown_hours,
                                     time.time(), clock=clock, zone=zone)


def create_in_transaction(conn, company, title, owners, factor, cooldown_hours, now,
                          *, order_id=None, clock="elapsed", zone="UTC"):
    project = {"id": uuid4().hex, "title": title}
    if order_id:
        project["order_id"] = order_id
    save(conn, project["id"], company, "project", project, now)
    nodes = [(uuid4().hex, company, project["id"], stage, owners.get(stage, owner),
              hours * 3600, factor, cooldown_hours * 3600, i, clock, zone)
             for i, (stage, _, owner, hours) in enumerate(STAGES)]
    conn.executemany("""INSERT INTO nodes (id, company, project, stage, owner, fallback, factor, cooldown,
                                          ordinal, clock, zone)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", nodes)
    activate(conn, nodes[0][0], now)
    return project


def baseline(conn, node, anchor):
    rows = conn.execute("""
        SELECT COALESCE(service_seconds, finished-started) AS duration
        FROM nodes WHERE company=? AND stage=? AND clock=? AND zone=? AND started IS NOT NULL
          AND finished>=? AND finished<=? AND finished>=started AND id<>?
          AND (clock='elapsed' OR service_seconds IS NOT NULL)
        ORDER BY finished DESC LIMIT ?
    """, (node["company"], node["stage"], node["clock"], node["zone"],
          anchor - BASELINE_WINDOW, anchor, node["id"], BASELINE_LIMIT))
    samples = sorted(row["duration"] for row in rows)
    if len(samples) < 3:
        return node["fallback"], len(samples), "preset"
    # With enough evidence, trim both tails to prevent an exceptional stall from setting the SLA.
    trim = max(1, len(samples) // 10) if len(samples) >= 5 else 0
    values = samples[trim:len(samples)-trim]
    return max(1, sum(values) / len(values)), len(samples), "trimmed_mean" if trim else "mean"


def activate(conn, node_id, now):
    conn.execute("UPDATE nodes SET started=? WHERE id=? AND started IS NULL", (now, node_id))
    node = conn.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
    freeze(conn, node)


def freeze(conn, node):
    start = node["started"]
    expected, samples, method = baseline(conn, node, start)
    due = sla.deadline(start, expected * node["factor"], node["clock"], node["zone"])
    conn.execute("""UPDATE nodes SET baseline_seconds=?, baseline_samples=?, baseline_method=?,
                    baseline_at=?, due_at=?, next_check=? WHERE id=?""",
                 (expected, samples, method, start, due, due, node["id"]))
    return dict(node) | {"baseline_seconds": expected, "baseline_samples": samples, "baseline_method": method,
                         "baseline_at": start, "due_at": due, "next_check": due}


def wait_history(conn, company, project=None):
    waits = {}
    query = """SELECT w.* FROM node_waits w JOIN nodes n ON n.id=w.node WHERE n.company=?"""
    args = (company,)
    if project is not None:
        query += " AND n.project=?"
        args += (project,)
    for row in conn.execute(query, args):
        waits.setdefault(row["node"], []).append(row)
    return waits


def service_time(node, now, waits):
    start = node["started"]
    if start is None:
        return 0, 0
    stop = node["finished"] if node["finished"] is not None else now
    clock, zone = node["clock"], node["zone"]
    wait_time = sum(sla.seconds(max(start, wait["started"]),
                               min(stop, wait["ended"] if wait["ended"] is not None else stop), clock, zone)
                    for wait in waits)
    return max(0, sla.seconds(start, stop, clock, zone) - wait_time), wait_time


def describe(conn, node, now, waits):
    started, finished = node["started"], node["finished"]
    if started is not None and node["baseline_at"] == started:
        expected, samples, method = node["baseline_seconds"], node["baseline_samples"], node["baseline_method"]
    elif started is not None and finished is None:
        expected, samples, method = baseline(conn, node, started)
    else:
        expected, samples, method = node["fallback"], 0, "preset"
    elapsed, excluded = service_time(node, now, waits)
    waiting = next((wait for wait in waits if wait["ended"] is None), None)
    threshold = expected * node["factor"]
    state = ("pending" if started is None else "done" if finished is not None
             else "waiting" if waiting else "blocked" if elapsed > threshold else "active")
    wall = max(0, (finished if finished is not None else now) - started) if started is not None else 0
    return dict(node) | {"label": STAGE_NAMES[node["stage"]], "state": state, "samples": samples,
                        "baseline_source": "preset" if method == "preset" else "history",
                        "baseline_method": method,
                        "expected_hours": round(expected / 3600, 3),
                        "threshold_hours": round(threshold / 3600, 3),
                        "elapsed_hours": round(elapsed / 3600, 3),
                        "calendar_hours": round(wall / 3600, 3),
                        "excluded_wait_hours": round(excluded / 3600, 3),
                        "external_wait_hours": round(sum(max(0, min(finished if finished is not None else now,
                                              w["ended"] if w["ended"] is not None else now) - w["started"])
                                              for w in waits) / 3600, 3),
                        "wait_reason": waiting["reason"] if waiting else None}


def durations(conn, company, now, project=None):
    waits = wait_history(conn, company, project)
    rows = conn.execute("""
        SELECT n.*, json_extract(r.payload, '$.title') AS title
        FROM nodes n JOIN records r ON r.id=n.project
        WHERE n.company=? AND (? IS NULL OR n.project=?)
        ORDER BY r.created DESC, ordinal
    """, (company, project, project))
    for node in rows:
        yield describe(conn, node, now, waits.get(node["id"], []))


def node_by_id(conn, company, node_id):
    node = conn.execute("SELECT * FROM nodes WHERE company=? AND id=?", (company, node_id)).fetchone()
    if not node:
        raise HTTPException(404, "节点不存在")
    return node


def node_waits(conn, node_id):
    return list(conn.execute("SELECT * FROM node_waits WHERE node=? ORDER BY started", (node_id,)))


def complete(company, node_id, guard=None):
    with db(write=True) as conn:
        now = time.time()
        node = node_by_id(conn, company, node_id)
        if node["started"] is None:
            raise HTTPException(409, "请先完成前置节点")
        if node["finished"] is None:
            waits = node_waits(conn, node_id)
            if any(wait["ended"] is None for wait in waits):
                raise HTTPException(409, "请先结束外部等待")
            if guard:
                guard(conn, node)
            if node["baseline_at"] != node["started"]:
                node = freeze(conn, node)
            elapsed, _ = service_time(node, now, waits)
            conn.execute("UPDATE nodes SET finished=?, service_seconds=?, next_check=NULL WHERE id=?",
                         (now, elapsed, node_id))
            following = conn.execute("SELECT id FROM nodes WHERE project=? AND ordinal=?",
                                     (node["project"], node["ordinal"] + 1)).fetchone()
            if following:
                activate(conn, following["id"], now)
    return {"id": node_id, "state": "done"}


def set_wait(company, node_id, waiting, reason=None):
    with db(write=True) as conn:
        now = time.time()
        node = node_by_id(conn, company, node_id)
        if node["started"] is None or node["finished"] is not None:
            raise HTTPException(409, "只有进行中的节点可暂停或恢复")
        history = node_waits(conn, node_id)
        active = next((row for row in history if row["ended"] is None), None)
        if waiting and not active:
            conn.execute("INSERT INTO node_waits(node, reason, started) VALUES (?, ?, ?)",
                         (node_id, reason, now))
            conn.execute("UPDATE nodes SET next_check=NULL WHERE id=?", (node_id,))
        elif not waiting and active:
            conn.execute("UPDATE node_waits SET ended=? WHERE id=?", (now, active["id"]))
            if node["baseline_at"] != node["started"]:
                node = freeze(conn, node)
            elapsed, _ = service_time(node, now, node_waits(conn, node_id))
            due = sla.deadline(now, node["baseline_seconds"] * node["factor"] - elapsed, node["clock"], node["zone"])
            last = conn.execute("SELECT MAX(created) FROM notifications WHERE node=?", (node_id,)).fetchone()[0]
            check = max(due, last + node["cooldown"]) if last is not None else due
            conn.execute("UPDATE nodes SET due_at=?, next_check=? WHERE id=?", (due, check, node_id))
        return describe(conn, node_by_id(conn, company, node_id), now, node_waits(conn, node_id))


def scan(now=None):
    now = time.time() if now is None else now
    count = 0
    with db(write=True) as conn:
        due_rows = conn.execute("""
            SELECT n.*, json_extract(r.payload, '$.title') AS title
            FROM nodes n JOIN records r ON r.id=n.project
            WHERE n.started IS NOT NULL AND n.finished IS NULL AND n.next_check<?
            ORDER BY n.next_check, n.id LIMIT 500
        """, (now,)).fetchall()
        for row in due_rows:
            node = freeze(conn, row) if row["baseline_at"] != row["started"] else row
            waits = node_waits(conn, row["id"])
            elapsed, _ = service_time(node, now, waits)
            threshold = node["baseline_seconds"] * node["factor"]
            if any(w["ended"] is None for w in waits):
                conn.execute("UPDATE nodes SET next_check=NULL WHERE id=?", (node["id"],))
                continue
            if elapsed <= threshold:
                due = sla.deadline(now, max(1, threshold - elapsed), node["clock"], node["zone"])
                conn.execute("UPDATE nodes SET next_check=? WHERE id=?", (max(now + 1, due), node["id"]))
                continue
            last = conn.execute("SELECT MAX(created) FROM notifications WHERE node=?", (node["id"],)).fetchone()[0]
            if last is not None and now < last + node["cooldown"]:
                conn.execute("UPDATE nodes SET next_check=? WHERE id=?", (last + node["cooldown"], node["id"]))
                continue
            message = (f'{row["title"]}／{STAGE_NAMES[node["stage"]]} 已计时 {elapsed/3600:.3g} 小时，'
                       f'超过 {threshold/3600:.3g} 小时阈值。请更新进度。')
            conn.execute("INSERT INTO notifications VALUES (?, ?, ?, ?, ?, ?, NULL)",
                         (uuid4().hex, node["id"], node["company"], node["owner"], message, now))
            conn.execute("UPDATE nodes SET next_check=? WHERE id=?", (now + node["cooldown"], node["id"]))
            count += 1
    return count


def inbox(company, owner):
    with db() as conn:
        return [dict(row) for row in conn.execute("""
            SELECT * FROM notifications WHERE company=? AND (? IS NULL OR owner=?)
            ORDER BY created DESC LIMIT 200
        """, (company, owner, owner))]


def mark_read(company, notification):
    with db(write=True) as conn:
        updated = conn.execute(
            "UPDATE notifications SET read_at=COALESCE(read_at,?) WHERE company=? AND id=?",
            (time.time(), company, notification)
        )
        if not updated.rowcount:
            raise HTTPException(404, "通知不存在")
    return {"id": notification, "read": True}
