"""Project handoffs, completion-time baselines and automatic in-app reminders."""
import time
from uuid import uuid4

from fastapi import HTTPException

from .store import db, save

STAGES = (
    ("discovery", "市场调研", "增长负责人", 24),
    ("compliance", "合规复核", "合规负责人", 48),
    ("sales", "需求确认", "销售负责人", 24),
    ("purchase", "采购与排产", "供应链负责人", 72),
    ("delivery", "交付确认", "物流负责人", 48),
)
STAGE_NAMES = {stage: label for stage, label, _, _ in STAGES}


def create(company, title, owners, factor, cooldown_hours):
    now = time.time()
    with db(write=True) as conn:
        return create_in_transaction(conn, company, title, owners, factor, cooldown_hours, now)


def create_in_transaction(conn, company, title, owners, factor, cooldown_hours, now):
    project = uuid4().hex
    save(conn, project, company, "project", {"id": project, "title": title}, now)
    conn.executemany(
        "INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?)",
        [(uuid4().hex, company, project, stage, owners.get(stage, owner),
          now if i == 0 else None, hours * 3600, factor, cooldown_hours * 3600, i)
         for i, (stage, _, owner, hours) in enumerate(STAGES)]
    )
    return {"id": project, "title": title}


def durations(conn, company, now, project=None):
    rows = conn.execute("""
        SELECT n.*, json_extract(r.payload, '$.title') AS title
        FROM nodes n JOIN records r ON r.id=n.project
        WHERE n.company=? AND (? IS NULL OR n.project=?)
        ORDER BY r.created DESC, ordinal
    """, (company, project, project))
    for node in rows:
        baseline = conn.execute("""
            SELECT AVG(finished-started), COUNT(*) FROM nodes
            WHERE company=? AND stage=? AND finished IS NOT NULL AND id<>? AND finished<=?
        """, (company, node["stage"], node["id"], node["started"] or now)).fetchone()
        samples = baseline[1]
        expected = baseline[0] if samples >= 3 else node["fallback"]
        started, finished = node["started"], node["finished"]
        elapsed = max(0, (finished if finished is not None else now) - started) if started is not None else 0
        threshold = expected * node["factor"]
        state = ("pending" if started is None else "done" if finished is not None
                 else "blocked" if elapsed > threshold else "active")
        yield dict(node) | {"label": STAGE_NAMES[node["stage"]], "state": state, "samples": samples,
                            "baseline_source": "history" if samples >= 3 else "preset",
                            "expected_hours": round(expected / 3600, 3),
                            "threshold_hours": round(threshold / 3600, 3),
                            "elapsed_hours": round(elapsed / 3600, 3)}


def complete(company, node_id):
    now = time.time()
    with db(write=True) as conn:
        node = conn.execute("SELECT * FROM nodes WHERE company=? AND id=?", (company, node_id)).fetchone()
        if not node:
            raise HTTPException(404, "节点不存在")
        if node["started"] is None:
            raise HTTPException(409, "请先完成前置节点")
        if node["finished"] is None:
            conn.execute("UPDATE nodes SET finished=? WHERE id=?", (now, node_id))
            conn.execute("UPDATE nodes SET started=? WHERE project=? AND ordinal=? AND started IS NULL",
                         (now, node["project"], node["ordinal"] + 1))
    return {"id": node_id, "state": "done"}


def scan(now=None):
    now = time.time() if now is None else now
    count = 0
    with db(write=True) as conn:
        companies = conn.execute(
            "SELECT DISTINCT company FROM nodes WHERE started IS NOT NULL AND finished IS NULL"
        ).fetchall()
        for row in companies:
            for node in durations(conn, row["company"], now):
                if node["state"] != "blocked":
                    continue
                last = conn.execute("SELECT MAX(created) FROM notifications WHERE node=?",
                                    (node["id"],)).fetchone()[0]
                if last is not None and now < last + node["cooldown"]:
                    continue
                message = (f'{node["title"]}／{node["label"]} 已耗时 {node["elapsed_hours"]:g} 小时，'
                           f'超过 {node["threshold_hours"]:g} 小时阈值。请更新进度。')
                conn.execute("INSERT INTO notifications VALUES (?, ?, ?, ?, ?, ?, NULL)",
                             (uuid4().hex, node["id"], row["company"], node["owner"], message, now))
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
