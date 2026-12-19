"""Apply server-side drafts and restore immutable plan snapshots."""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .models import Model, Product, Text
from .model_log import timestamp
from .planning import schedule
from .risk_center import dispositions, evidence_key, inputs
from .store import db, encode

router = APIRouter(prefix="/assessments/{assessment_id}", tags=["方案决策"])


class Restore(Model):
    expected_version: int = Field(ge=1)
    reason: Text


class Decision(Restore):
    report_id: int = Field(ge=1)
    source_id: Text
    action: Literal["adopt", "defer", "reject", "switch", "keep"]


def latest(conn, aid):
    row = conn.execute(
        "SELECT number,plan FROM versions WHERE assessment=? ORDER BY number DESC LIMIT 1", (aid,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "项目不存在")
    return row


def record(conn, aid, request, *, plan=None, item=None, restore=None):
    created = timestamp()
    version = request.expected_version
    action = request.action if item else "restore"
    title = item["title"] if item else f"恢复 v{restore}"
    if plan is not None:
        version += 1
        reason = ("采纳 " + title if item else title) + " · " + request.reason
        conn.execute(
            "INSERT INTO versions VALUES(?,?,?,?,NULL,?)",
            (aid, version, created, reason, encode(plan)),
        )
    cursor = conn.execute(
        """INSERT INTO plan_decisions
        (assessment,created,report_id,source_id,evidence_key,action,reason,base_version,
        result_version,restored_from,title,url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            aid,
            created,
            request.report_id if item else None,
            request.source_id if item else None,
            evidence_key(item) if item else None,
            action,
            request.reason,
            request.expected_version,
            version,
            restore,
            title,
            item["evidence"].get("original_url") if item else None,
        ),
    )
    return dict(
        conn.execute("SELECT * FROM plan_decisions WHERE id=?", (cursor.lastrowid,)).fetchone()
    )


def apply_draft(current, product, item):
    plan = json.loads(current["plan"])
    tasks = plan["tasks"]
    index = {t["id"]: t for t in tasks}
    draft = item["draft"]
    for change in draft["changes"]:
        task = index[change["task_id"]]
        task["owner"] = change.get("proposed_owner") or task["owner"]
        task["days"] += change["extra_days"]
        task["priority"] = change["priority"]
        if change["extra_cny"] is None:
            task["min_cny"] = task["max_cny"] = None
        elif task["min_cny"] is not None:
            low, high = change["extra_cny"]
            task["min_cny"] += low
            task["max_cny"] += high
        task.setdefault("risk_actions", []).append(
            {
                **change,
                "evidence_key": evidence_key(item),
                "version": current["number"] + 1,
                "title": item["title"],
                "url": item["evidence"].get("original_url"),
            }
        )
    updated = schedule(tasks, product, plan.get("caps"))
    if (
        updated["duration_days"] != draft["proposed_days"]
        or updated["cost"]["one_time"] != draft["proposed_cny"]
    ):
        raise HTTPException(409, "草案测算与当前计划不一致，请重新分析")
    plan.update(updated)
    if plan["paths"]:
        plan["paths"][0].update(
            duration_days=updated["duration_days"], one_time_cny=updated["cost"]["one_time"]
        )
    return plan


@router.post("/risk-center/decisions")
def decide(assessment_id: str, request: Decision):
    request.action = {"switch": "adopt", "keep": "reject"}.get(request.action, request.action)
    with db(write=True) as conn:
        current = latest(conn, assessment_id)
        prior = conn.execute(
            """SELECT * FROM plan_decisions WHERE assessment=? AND report_id=?
                          AND source_id=? ORDER BY id DESC LIMIT 1""",
            (assessment_id, request.report_id, request.source_id),
        ).fetchone()
        if (
            prior
            and prior["action"] == request.action
            and prior["base_version"] == request.expected_version
        ):
            return dict(prior)
        if current["number"] != request.expected_version:
            raise HTTPException(409, "执行方案已更新，请刷新并重新分析")
        row = conn.execute(
            "SELECT * FROM risk_reports WHERE assessment=? AND id=?",
            (assessment_id, request.report_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "未找到本项目的风险报告")
        report = json.loads(row["payload"])
        item = next((i for i in report["items"] if i["source_id"] == request.source_id), None)
        if not item or not item["relevant"] or not item.get("draft"):
            raise HTTPException(404, "无可操作的草案")
        _, context, fingerprint = inputs(conn, assessment_id)
        if row["fingerprint"] != fingerprint or item["draft"]["base_version"] != current["number"]:
            raise HTTPException(409, "信源或方案已变更，请重新分析")
        status = dispositions(conn, assessment_id, [item], context["tasks"]).get(request.source_id)
        if status and status["action"] in {"adopt", "reject"}:
            raise HTTPException(409, "此项风险已有处理结论")
        plan = None
        if request.action == "adopt":
            if item["evidence"].get("unverified"):
                raise HTTPException(409, "舆情不能作为切换方案的依据")
            plan = apply_draft(current, Product.model_validate(context["project"]), item)
        decision = record(conn, assessment_id, request, plan=plan, item=item)
        if plan:
            revised = {change["task_id"] for change in item["draft"]["changes"]}
            for r in conn.execute(
                "SELECT task,completed FROM task_completion WHERE assessment=? AND version=?",
                (assessment_id, current["number"]),
            ):
                if r["task"] not in revised:
                    conn.execute(
                        "INSERT INTO task_completion VALUES(?,?,?,?)",
                        (assessment_id, decision["result_version"], *r),
                    )
        return decision


@router.get("/decisions")
def decisions(assessment_id: str):
    with db() as conn:
        latest(conn, assessment_id)
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM plan_decisions WHERE assessment=? ORDER BY id DESC", (assessment_id,)
            )
        ]


@router.post("/versions/{number}/restore")
def restore(assessment_id: str, number: int, request: Restore):
    with db(write=True) as conn:
        current = latest(conn, assessment_id)
        if current["number"] != request.expected_version:
            prior = conn.execute(
                """SELECT * FROM plan_decisions WHERE assessment=? AND base_version=?
                                  AND restored_from=?""",
                (assessment_id, request.expected_version, number),
            ).fetchone()
            if prior:
                return dict(prior)
            raise HTTPException(409, "方案版本已变化，请先刷新")
        if number == current["number"]:
            raise HTTPException(409, "该版本已在执行")
        target = conn.execute(
            "SELECT plan FROM versions WHERE assessment=? AND number=?", (assessment_id, number)
        ).fetchone()
        if not target:
            raise HTTPException(404, "方案版本不存在")
        return record(conn, assessment_id, request, plan=json.loads(target["plan"]), restore=number)
