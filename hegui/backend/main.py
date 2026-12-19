import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError

from .catalog import classify, GOODS, VERSION
from . import collection, decisions, discovery, extraction, regulations, strategy
from .eping import router as eping_router
from .model_log import router as model_router, skipped
from .risk_center import router as risk_router
from .watch import router as watch_router
from .generator import generate
from .models import Model, Product, Replay, Status
from .planning import schedule
from .signals import evaluate_event, signals
from .store import db, encode


app = FastAPI(
    lifespan=collection.lifespan,
    title="Transea 企业出海合规预检",
    version="1.0",
    description="多市场项目监控。官方条文核验暂支持德国市场。所有评估与事件可在本地回放，条款与最终归类需专业复核。",
)
app.include_router(strategy.router)
app.include_router(eping_router)
app.include_router(watch_router)
app.include_router(model_router)
app.include_router(risk_router)
app.include_router(regulations.router)
app.include_router(collection.router)
app.include_router(extraction.router)
app.include_router(decisions.router)


def now():
    return datetime.now(timezone.utc).isoformat()


def find(conn, assessment_id):
    row = conn.execute("SELECT * FROM assessments WHERE id=?", (assessment_id,)).fetchone()
    if not row:
        raise HTTPException(404, "未找到评估项目")
    return row


def snapshot(conn, assessment_id, version=None):
    if version is None:
        row = conn.execute(
            "SELECT * FROM versions WHERE assessment=? ORDER BY number DESC LIMIT 1",
            (assessment_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM versions WHERE assessment=? AND number=?", (assessment_id, version)
        ).fetchone()
    if not row:
        raise HTTPException(404, "未找到方案版本")
    return dict(
        version=row["number"],
        created=row["created"],
        reason=row["reason"],
        event_id=row["event_id"],
        plan=json.loads(row["plan"]),
    )


def new_assessment(product, parent=None):
    aid = uuid4().hex
    classification = classify(product)
    profile = strategy.build(aid, product, classification)
    classification["search_terms"] = profile["keywords"] + profile["local_terms"]
    search = regulations.discover(aid, product.model_dump(mode="json"), classification).copy()
    classification["regulatory_queries"] = search.pop("queries")
    if search["verified"]:
        cards, questions, tasks, options, generation = generate(aid, product, classification)
    else:
        skipped(aid, "assessment", "未取得经核验的联网条文")
        cards, questions, tasks, options = [], [], [], []
        generation = dict(mode="unavailable", reason=search["error"])
    plan = schedule(tasks, product)
    if not cards:
        plan["cost"]["one_time"] = None
    if options:
        options[0].update(
            one_time_cny=plan["cost"]["one_time"], duration_days=plan["duration_days"]
        )
    plan["paths"] = options
    supplemental = discovery.research(
        aid,
        product.model_dump(mode="json"),
        generation.get("additional_checks", []),
        tasks,
        classification,
    )
    blocked = any(card["status"] == Status.FAILED for card in cards)
    state = (
        "评估未完成，待重试"
        if not cards
        else (
            "需先整改，待复核"
            if blocked
            else (
                "部分核验，待复核"
                if len(cards) < len(classification["regulatory_queries"])
                else "已初评，待复核"
            )
        )
    )
    if product.destination != "DE":
        state = "该市场暂不支持官方条文核验，需人工复核"
    evaluation = dict(
        information=strategy.completeness(profile, questions),
        classification=classification,
        regulation_search=search,
        cards=cards,
        questions=questions,
        conclusion=state,
        generation=generation,
        supplementary_checks=supplemental,
        data_mode="仅依据本次 AI 联网检索并核验的条文。检索范围及版本适用性待复核。工期与费用为估算。",
        disclaimer="上市前合规预检与行动建议，最终归类和条款适用性须经专业复核。",
    )
    created = now()
    with db(write=True) as conn:
        conn.execute(
            "INSERT INTO assessments VALUES (?,?,?,?,?)",
            (aid, parent, created, product.model_dump_json(), encode(evaluation)),
        )
        enabled = True
        if parent:
            previous = strategy.get(conn, parent)
            enabled = previous["enabled"]
            if enabled:
                previous.pop("enabled")
                strategy.save(conn, parent, previous)
                conn.execute("UPDATE monitoring SET enabled=0 WHERE assessment=?", (parent,))
        strategy.save(conn, aid, profile, enabled)
        conn.execute(
            "INSERT INTO versions VALUES (?,1,?,?,NULL,?)",
            (aid, created, "产品事实初评", encode(plan)),
        )
    return dict(
        id=aid,
        parent_id=parent,
        created=created,
        product=product,
        monitoring=profile | dict(enabled=enabled),
        **evaluation,
        version=1,
        plan=plan
    )


@app.get("/health")
def health():
    with db() as conn:
        conn.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "catalog": VERSION,
        "monitor": "daily" if collection.enabled() else "manual",
    }


@app.get("/demo/product")
def demo_product():
    return json.loads(Path(__file__).with_name("demo_product.json").read_text("utf-8"))


@app.get("/catalog/goods")
def goods():
    return {
        "version": VERSION,
        "mode": "模拟查询库",
        "candidates": [
            dict(description=label, keywords=keywords, hs=hs, cn_de=cn)
            for label, keywords, hs, cn in GOODS
        ],
    }


@app.get("/assessments")
def assessments():
    with db() as conn:
        result = []
        for row in conn.execute(
            "SELECT id,created,product,evaluation FROM assessments ORDER BY created DESC"
        ):
            product = json.loads(row["product"])
            ev = json.loads(row["evaluation"])
            result.append(
                dict(
                    id=row["id"],
                    created=row["created"],
                    name=product.get("project_name") or product["product_name"],
                    destination=product["destination"],
                    product_category=product.get("product_category"),
                    information_status=ev.get("information", {}).get(
                        "status", "信息不全" if ev["questions"] else "待检查"
                    ),
                )
            )
        return result


@app.post("/assessments", status_code=201)
def create(product: Product):
    return new_assessment(product)


@app.get("/assessments/{assessment_id}")
def read(assessment_id: str):
    with db() as conn:
        row = find(conn, assessment_id)
        latest = snapshot(conn, assessment_id)
        return dict(
            id=assessment_id,
            parent_id=row["parent"],
            created=row["created"],
            product=json.loads(row["product"]),
            monitoring=strategy.get(conn, assessment_id),
            **json.loads(row["evaluation"]),
            version=latest["version"],
            completed_tasks=completed_tasks(conn, assessment_id, latest["version"]),
            plan=latest["plan"]
        )


class TaskProgress(Model):
    expected_version: int
    completed: bool


def completed_tasks(conn, assessment_id, version):
    return [
        r["task"]
        for r in conn.execute(
            "SELECT task FROM task_completion WHERE assessment=? AND version=? ORDER BY task",
            (assessment_id, version),
        )
    ]


@app.put("/assessments/{assessment_id}/tasks/{task_id}")
def mark_task(assessment_id: str, task_id: str, request: TaskProgress):
    """完成标记按执行版本保存，独立于方案快照与合规判定。"""
    with db(write=True) as conn:
        current = snapshot(conn, assessment_id)
        version = current["version"]
        if version != request.expected_version:
            raise HTTPException(409, "执行方案已更新，请刷新后再操作")
        if not any(t["id"] == task_id for t in current["plan"]["tasks"]):
            raise HTTPException(404, "未找到该任务")
        key = (assessment_id, version, task_id)
        if request.completed:
            conn.execute("INSERT OR IGNORE INTO task_completion VALUES (?,?,?,?)", (*key, now()))
        else:
            conn.execute(
                "DELETE FROM task_completion WHERE assessment=? AND version=? AND task=?", key
            )
        return {"completed_tasks": completed_tasks(conn, assessment_id, version)}


@app.post("/assessments/{assessment_id}/verify-checks")
def verify_checks(assessment_id: str):
    with db() as conn:
        row = find(conn, assessment_id)
        evaluation = json.loads(row["evaluation"])
        version = snapshot(conn, assessment_id)
    candidates = evaluation["generation"].get("additional_checks", [])
    result = discovery.research(
        assessment_id,
        json.loads(row["product"]),
        candidates,
        version["plan"]["tasks"],
        evaluation["classification"],
    )
    with db(write=True) as conn:
        if (
            find(conn, assessment_id)["evaluation"] != row["evaluation"]
            or snapshot(conn, assessment_id)["version"] != version["version"]
        ):
            raise HTTPException(409, "项目已更新，请重新核查")
        previous = evaluation.get("supplementary_checks", {})
        if result.get("error") and previous.get("items"):
            raise HTTPException(502, "核查失败，保留上次结果")
        evaluation["supplementary_checks"] = result
        conn.execute(
            "UPDATE assessments SET evaluation=? WHERE id=?", (encode(evaluation), assessment_id)
        )
    return result


@app.post("/assessments/{assessment_id}/reassess", status_code=201)
def reassess(assessment_id: str):
    with db() as conn:
        product = Product.model_validate_json(find(conn, assessment_id)["product"])
    return new_assessment(product, parent=assessment_id)


@app.post("/assessments/{assessment_id}/answers", status_code=201)
def answer(
    assessment_id: str,
    answers: Annotated[
        dict, Body(description="补充的产品字段；生成关联的新评估，保留旧事实与历史。")
    ],
):
    with db() as conn:
        original = json.loads(find(conn, assessment_id)["product"])
    if not answers:
        raise HTTPException(422, "请至少补充一项产品事实")
    if "product_category" in answers and original.get("product_category") == original.get(
        "product_name"
    ):
        answers.setdefault("product_name", answers["product_category"])
    if any(
        field in answers and answers[field] != original.get(field)
        for field in ("hs_code", "product_name", "product_category")
    ):
        answers.setdefault("hs_confirmed", False)
    # A revised value cannot inherit the original document's confidence.
    original["provenance"] = {k: v for k, v in original["provenance"].items() if k not in answers}
    for key in ("provenance", "test_results"):
        if isinstance(answers.get(key), dict):
            answers[key] = original[key] | answers[key]
    try:
        product = Product.model_validate(original | answers)
    except ValidationError as exc:
        raise HTTPException(
            422, exc.errors(include_url=False, include_context=False, include_input=False)
        ) from exc
    return new_assessment(product, parent=assessment_id)


@app.get("/assessments/{assessment_id}/versions")
def versions(assessment_id: str):
    with db() as conn:
        find(conn, assessment_id)
        return [
            dict(row)
            for row in conn.execute(
                "SELECT number,created,reason,event_id FROM versions WHERE assessment=? ORDER BY number DESC",
                (assessment_id,),
            )
        ]


@app.get("/assessments/{assessment_id}/versions/{number}")
def get_version(assessment_id: str, number: int):
    with db() as conn:
        return snapshot(conn, assessment_id, number)


@app.get("/monitor/signals")
def list_signals():
    return dict(
        mode="本地模拟",
        live_notifications="/monitor/eping",
        coverage=["DE", "家用电器", "包装与关税"],
        last_live_check=None,
        signals=signals(),
    )


@app.get("/assessments/{assessment_id}/events")
def history(assessment_id: str):
    with db() as conn:
        find(conn, assessment_id)
        return [
            dict(
                id=r["id"],
                created=r["created"],
                request=json.loads(r["request"]),
                **json.loads(r["outcome"])
            )
            for r in conn.execute(
                "SELECT * FROM replays WHERE assessment=? ORDER BY id", (assessment_id,)
            )
        ]


@app.post("/assessments/{assessment_id}/events")
def replay(
    assessment_id: str,
    request: Replay,
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
):
    with db(write=True) as conn:
        row = find(conn, assessment_id)
        product = Product.model_validate_json(row["product"])
        if idempotency_key:
            old = conn.execute(
                "SELECT * FROM replays WHERE assessment=? AND request_key=?",
                (assessment_id, idempotency_key),
            ).fetchone()
            if old:
                if json.loads(old["request"]) != request.model_dump():
                    raise HTTPException(409, "同一 Idempotency-Key 已用于其他输入")
                return dict(id=old["id"], **json.loads(old["outcome"]))
        current = snapshot(conn, assessment_id)
        # A subsequent replay starts with the last approved or restored snapshot.
        anchor = conn.execute(
            "SELECT number,created,plan FROM versions WHERE assessment=? AND event_id IS NULL ORDER BY number DESC LIMIT 1",
            (assessment_id,),
        ).fetchone()
        base = json.loads(anchor["plan"])
        # Most recent state of each scenario; a withdrawal cancels only that scenario.
        active = {}
        for prior in conn.execute(
            "SELECT scenario,outcome,request FROM replays WHERE assessment=? AND created>=? ORDER BY id",
            (assessment_id, anchor["created"]),
        ):
            if prior["scenario"] == "withdrawal":
                active.pop(json.loads(prior["request"])["withdraw_event"], None)
            else:
                active[prior["scenario"]] = json.loads(prior["outcome"])
        if request.event == "withdrawal":
            target = request.withdraw_event
            if target not in active:
                raise HTTPException(409, "没有可撤回的对应事件")
            active.pop(target)
            outcome = dict(
                scenario="withdrawal",
                mode="模拟",
                withdrawn=target,
                reason="模拟撤回或澄清，复核该事件触发的准备工作。",
                records=[],
                upgrade=False,
            )
        else:
            outcome = evaluate_event(request, product, base["tasks"])
            active[request.event] = outcome
        deadlines = [r["deadline_day"] for r in active.values() if r.get("upgrade")]
        tasks = base["tasks"]
        cap = dict(base.get("caps", {}))
        if deadlines:
            cap["pack"] = min(deadlines + [cap["pack"]]) if "pack" in cap else min(deadlines)
            for t in tasks:
                if t["id"] == "pack":
                    t["priority"] = "P0"
        plan = schedule(tasks, product, cap)
        if cap:
            plan["caps"] = cap
        plan["paths"] = base["paths"]
        previous_tasks = {t["id"]: t for t in current["plan"]["tasks"]}
        changed = [t["id"] for t in tasks if t != previous_tasks[t["id"]]]
        number = current["version"] + bool(changed)
        outcome.update(version=number, previous_version=current["version"], changed_tasks=changed)
        created = now()
        event_id = conn.execute(
            "INSERT INTO replays(assessment,created,scenario,request,outcome,request_key) VALUES (?,?,?,?,?,?)",
            (
                assessment_id,
                created,
                request.event,
                request.model_dump_json(),
                encode(outcome),
                idempotency_key,
            ),
        ).lastrowid
        if changed:
            conn.execute(
                "INSERT INTO versions VALUES (?,?,?,?,?,?)",
                (assessment_id, number, created, outcome["reason"], event_id, encode(plan)),
            )
        return dict(id=event_id, **outcome)


@app.get("/", include_in_schema=False)
def home():
    return frontend("index.html")


@app.get("/{asset}", include_in_schema=False)
def frontend(asset: str):
    allowed = {
        "risks.html",
        "index.html",
        "updates.html",
        "roadmap.html",
        "styles.css",
        "demo.js",
        "risk-center.js",
        "project.js",
        "sample.js",
        "kettle.png",
    }
    if asset not in allowed:
        raise HTTPException(404)
    return FileResponse(Path(__file__).resolve().parent.parent / asset)
