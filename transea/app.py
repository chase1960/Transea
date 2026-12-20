"""Transea platform API and single-process development runtime."""
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Event, Thread
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4
import json
import logging
import os
import re
import time

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, Field, StringConstraints, field_validator, model_validator

from engineering.domain import ROOT, Scenario, evaluate
from . import connectors, crm, feedback, idempotency, jobs, orders, readiness, research, workflow
from .api_contract import Company, Input, Long, Market, Short
from .order_api import router as order_router
from .review_api import router as review_router
from .catalog import CAMPAIGNS, COMPANIES, MARKETS
from .store import database_path, db, get, initialize, listing, save, update

log = logging.getLogger(__name__)
SITE = ROOT / "frontend"
class SimInput(Input):
    market: Market
    prices: list[float] = Field(min_length=2, max_length=3)
    approved: Literal[True]

    @field_validator("prices")
    @classmethod
    def valid_prices(cls, prices):
        amounts = [round(price, 2) for price in prices]
        if any(not 0.01 <= price <= 1000000 for price in amounts) or len(set(amounts)) != len(amounts):
            raise ValueError("请输入 2 至 3 个不同的有效价格")
        return amounts


class MarketInput(Input):
    market: Market
    approved: Literal[True]


class SignalInput(Input):
    market: Market
    headline: Short
    source: Short
    tone: Literal["positive", "neutral", "negative"]


class RemediationInput(Input):
    report_id: int = Field(gt=0)
    source_id: Short
    expected_version: int = Field(gt=0)
    action: Literal["adopt", "defer", "reject"]
    reason: Long


class ConversationTurn(Input):
    role: Literal["customer", "sales"]
    text: Long


class ContactInput(Input):
    name: Short
    lead_id: Short | None = None
    profile_url: Annotated[str, StringConstraints(max_length=500)] | None = None
    sales_owner: Short
    last_contact: AwareDatetime
    messages: list[ConversationTurn] = Field(min_length=1, max_length=50)

    @field_validator("profile_url")
    @classmethod
    def supported_profile(cls, url):
        if url and not connectors.platform_profile(url):
            raise ValueError("请提供公开 Instagram 或 LinkedIn 个人资料链接")
        return url

    @field_validator("last_contact")
    @classmethod
    def not_future(cls, value):
        if value > datetime.now(timezone.utc):
            raise ValueError("最近联系时间不能晚于当前时间")
        return value


class ProjectInput(Input):
    title: Short
    owners: dict[Literal["discovery", "compliance", "sales", "purchase", "delivery"], Short] = Field(default_factory=dict)
    factor: float = Field(1.5, gt=1, le=10)
    cooldown_hours: float = Field(24, ge=1, le=720)
    clock: Literal["elapsed", "business"] = "elapsed"
    timezone: Short = "UTC"

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, zone):
        try:
            return ZoneInfo(zone).key
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("请提供有效的 IANA 时区，例如 Asia/Shanghai") from None


class WaitInput(Input):
    waiting: bool
    reason: Short | None = None

    @model_validator(mode="after")
    def reason_required(self):
        if self.waiting and not self.reason:
            raise ValueError("暂停时请填写外部等待原因")
        return self


class Approved(Input):
    approved: Literal[True]


class ApprovalInput(Input):
    kind: Literal["greet", "followup", "image", "video", "order"]
    target: Short | None = None
    scene: Literal["solo", "family", "shop"] | None = None
    sentence: Long | None = None
    contact_id: Short | None = None
    experiment_id: Short | None = None
    offer_id: Short | None = None

    @model_validator(mode="after")
    def order_references(self):
        if self.kind != "order" and (self.contact_id or self.experiment_id or self.offer_id):
            raise ValueError("只有出海单草案可指定客户或报价组合")
        if bool(self.experiment_id) != bool(self.offer_id):
            raise ValueError("请同时提供预演编号与报价组合")
        if self.experiment_id and not self.contact_id:
            raise ValueError("关联报价组合时请指定联系人")
        return self


class DecisionInput(Input):
    decision: Literal["approve", "decline"]


def var_path():
    return database_path().parent


def timer(stop):
    while not stop.is_set():
        try:
            workflow.scan()
        except Exception:
            log.exception("Workflow reminder scan failed")
        stop.wait(30)


@asynccontextmanager
async def lifespan(app):
    initialize()
    orders.migrate_legacy()
    jobs.recover_media()
    stop = Event()
    hegui_stop = Event()
    collector = None
    if os.getenv("TRANSEA_HEGUI_AUTO_COLLECT") == "1":
        from hegui.backend.collection import loop
        collector = Thread(target=loop, args=(hegui_stop,), daemon=True, name="hegui-monitoring")
        collector.start()
    worker = Thread(target=timer, args=(stop,), name="workflow-reminders", daemon=True)
    worker.start()
    runners = []
    if os.getenv("TRANSEA_EMBEDDED_WORKERS", "1") == "1":
        for kind in ("simulation", "message", "media"):
            runner = Thread(target=jobs.run_loop, args=(stop, kind), name=f"jobs-{kind}", daemon=True)
            runner.start()
            runners.append(runner)
    try:
        yield
    finally:
        stop.set()
        hegui_stop.set()
        worker.join(timeout=2)
        for runner in runners:
            runner.join(timeout=2)
        if collector:
            collector.join(timeout=2)


app = FastAPI(title="Transea 出海增长 API", version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=SITE), name="assets")
app.include_router(order_router)
app.include_router(review_router)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(SITE / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "database": "sqlite", "mode": "local",
            "search_configured": bool(os.getenv("TRANSEA_SEARCH_KEY")),
            "message_gateway": bool(os.getenv("TRANSEA_MESSAGE_WEBHOOK"))}


@app.get("/api/{company}/readiness")
def deliverability(company: Company):
    return readiness.snapshot(company)


@app.get("/api/companies")
def companies():
    return {"companies": list(COMPANIES.values()), "markets": MARKETS}


@app.get("/api/{company}/research/archive")
def archives(company: Company):
    return research.archived() if company == "hearth" else {"source": "none", "profiles": [], "offers": []}


@app.post("/api/{company}/research/jobs", status_code=202)
def start_simulation(company: Company, spec: SimInput, request_key: idempotency.RequestKey = None):
    now = time.time()
    entry = {"id": uuid4().hex, "status": "running", "queue_state": "queued", "started": now, "market": spec.market}
    payload = {"company": company, "market": spec.market,
               "offers": [{"id": f"offer_{i + 1}", "price": price} for i, price in enumerate(spec.prices)]}
    with db(write=True) as conn:
        previous = idempotency.replay(conn, company, "simulation", request_key, spec)
        if previous is not None:
            return previous
        running = conn.execute("""SELECT 1 FROM jobs WHERE company=? AND kind='simulation'
                                  AND state IN ('queued','working')""", (company,)).fetchone()
        if running:
            raise HTTPException(409, "该企业已有进行中的市场预演")
        save(conn, entry["id"], company, "simulation", entry, now)
        jobs.enqueue(conn, entry["id"], company, "simulation", payload, now)
        idempotency.remember(conn, company, "simulation", request_key, spec, entry["id"])
    return entry


@app.get("/api/{company}/research/jobs")
def simulations(company: Company, market: Market | None = None, compact: bool = False):
    with db() as conn:
        if market is None:
            records = listing(conn, company, "simulation", 20)
        else:
            rows = conn.execute("""SELECT payload FROM records WHERE company=? AND kind='simulation'
                                   AND COALESCE(json_extract(payload,'$.market'),json_extract(payload,'$.result.market'))=?
                                   ORDER BY created DESC LIMIT 20""", (company, market))
            records = [json.loads(row["payload"]) for row in rows]
        active = {row["id"]: row["state"] for row in conn.execute(
            "SELECT id,state FROM jobs WHERE company=? AND kind='simulation' AND state<>'done'", (company,))}
    now = time.time()
    for record in records:
        if record["id"] in active:
            record["queue_state"] = active[record["id"]]
        elif record["status"] == "running" and now - record["started"] >= 510:
            record["status"] = "interrupted"
        if compact and record.get("result"):
            data = record["result"]
            record["result"] = {key: data[key] for key in (
                "source", "sku", "market", "model", "profiles", "offers", "sample", "price_recommendation"
            ) if key in data}
    return records


@app.get("/api/{company}/research/jobs/{job_id}/status")
def simulation_status(company: Company, job_id: str):
    with db() as conn:
        row = conn.execute("""SELECT r.id, j.state AS queue_state,
                                     json_extract(r.payload,'$.status') AS status,
                                     json_extract(r.payload,'$.started') AS started,
                                     json_extract(r.payload,'$.detail') AS detail
                              FROM records r LEFT JOIN jobs j ON j.id=r.id
                              WHERE r.id=? AND r.company=? AND r.kind='simulation'""",
                           (job_id, company)).fetchone()
    if row is None:
        raise HTTPException(404, "预演任务不存在")
    status = dict(row)
    if status["status"] == "running" and status["queue_state"] is None and time.time()-status["started"] >= 510:
        status["status"] = "interrupted"
    return status


@app.get("/api/{company}/compliance")
def precheck(company: Company, market: Market = "US"):
    return connectors.compliance(company, market)


@app.post("/api/{company}/compliance")
def assess(company: Company, spec: MarketInput):
    result = jsonable_encoder(connectors.hegui_assess(company, spec.market))
    key = uuid4().hex
    with db(write=True) as conn:
        save(conn, key, company, "assessment", {"id": key, "market": spec.market, "report": result}, time.time())
    return result


@app.get("/api/{company}/compliance/history")
def assessments(company: Company):
    with db() as conn:
        return listing(conn, company, "assessment", 20)


def assessment_id(company, evaluation):
    with db() as conn:
        item = get(conn, evaluation, company, "assessment")
    if not item:
        raise HTTPException(404, "合规评估不存在")
    return item["report"]["id"]


@app.get("/api/{company}/compliance/{evaluation}/monitoring")
def risk_monitor(company: Company, evaluation: str):
    from hegui.backend.risk_center import current
    return current(assessment_id(company, evaluation))


@app.post("/api/{company}/compliance/{evaluation}/monitoring")
def collect_risks(company: Company, evaluation: str, approval: Approved):
    from hegui.backend.collection import refresh_project
    return refresh_project(assessment_id(company, evaluation))


@app.post("/api/{company}/compliance/{evaluation}/remediation")
def remediate(company: Company, evaluation: str, spec: RemediationInput):
    from hegui.backend.decisions import Decision, decide as hegui_decide
    return hegui_decide(assessment_id(company, evaluation), Decision(**spec.model_dump()))


@app.get("/api/{company}/signals")
def signals(company: Company, market: Market = "US"):
    from hegui.backend.signals import signals as replay
    with db() as conn:
        rows = [r for r in listing(conn, company, "signal", 500) if r["market"] == market]
    counts = Counter(r["tone"] for r in rows)
    return {"items": rows, "counts": {key: counts[key] for key in ("positive", "neutral", "negative")},
            "policy_replay": replay() if market == "DE" else [], "scope": "已登记市场信号"}


@app.post("/api/{company}/signals", status_code=201)
def add_signal(company: Company, signal: SignalInput):
    now = time.time()
    item = {"id": uuid4().hex, "created": now, **signal.model_dump()}
    with db(write=True) as conn:
        return save(conn, item["id"], company, "signal", item, now)


@app.get("/api/{company}/actions")
def plans(company: Company, market: Market = "US"):
    with db() as conn:
        search = next((run for run in listing(conn, company, "lead_search", 100) if run["market"] == market), None)
        leads = [get(conn, key, company, "lead") for key in search["ids"]] if search else []
        ranked = feedback.rank(conn, company, market, [lead for lead in leads if lead])
    return {"leads": ranked[:5],
            "campaigns": CAMPAIGNS if company == "hearth" else {},
            "greeting": "Hi, I work with Horizon industrial cleaning equipment. Are you evaluating floor-sweeping options for your facility?"}


@app.post("/api/{company}/actions/search")
def search_leads(company: Company, spec: MarketInput):
    if company != "sweep":
        raise HTTPException(422, "潜客检索适用于 B 端企业")
    now = time.time()
    rows = connectors.discover(company, spec.market)
    from hashlib import sha256
    with db(write=True) as conn:
        for item in rows:
            key = sha256(f"{company}:{spec.market}:{item['source']}".encode()).hexdigest()
            item.update(id=key, market=spec.market, found=now, match_score=item["score"])
            if get(conn, key, company, "lead"):
                update(conn, key, item)
            else:
                save(conn, key, company, "lead", item, now)
        ranked = feedback.rank(conn, company, spec.market, rows, now)
        save(conn, uuid4().hex, company, "lead_search", {
            "market": spec.market, "ids": [row["id"] for row in ranked],
            "ranking": [{"id": row["id"], "match_score": row["match_score"],
                         "feedback_score": row["feedback_score"], "rank": i}
                        for i, row in enumerate(ranked, 1)],
        }, now)
    return ranked[:5]


@app.get("/api/{company}/contacts")
def list_contacts(company: Company):
    return crm.contacts(company)


@app.post("/api/{company}/contacts/{contact_id}/extract")
def enhance_contact(company: Company, contact_id: str, approval: Approved):
    with db() as conn:
        contact = get(conn, contact_id, company, "contact")
    if not contact:
        raise HTTPException(404, "联系人不存在")
    extraction = connectors.ai_requirements(contact)
    with db(write=True) as conn:
        current = get(conn, contact_id, company, "contact")
        if current["updated"] != contact["updated"]:
            raise HTTPException(409, "对话发生变化，请重新提取")
        current["requirements"].update(extraction)
        current["updated"] = time.time()
        update(conn, contact_id, current)
    return current


@app.post("/api/{company}/contacts", status_code=201)
def add_contact(company: Company, contact: ContactInput, request_key: idempotency.RequestKey = None):
    result = crm.save_contact(company, contact, request_key=request_key)
    if result is None:
        raise HTTPException(404, "潜客不存在")
    return result


@app.put("/api/{company}/contacts/{contact_id}")
def edit_contact(company: Company, contact_id: str, contact: ContactInput):
    result = crm.save_contact(company, contact, contact_id)
    if result is None:
        raise HTTPException(404, "联系人或潜客不存在")
    return result


def order_draft(company, sentence):
    market_names = {"US": ("美国", "US", "USA"), "DE": ("德国", "DE", "Germany"),
                    "GB": ("英国", "GB", "UK")}
    markets = [code for code, names in market_names.items()
               if any(re.search(r"(?<![A-Za-z])" + name + r"(?![A-Za-z])", sentence, re.I) for name in names)]
    quantities = re.findall(r"(?<![\d.,+\-])(\d{1,7})\s*(?:台|件|套|units\b|pcs\b)", sentence, re.I)
    if len(markets) != 1 or len(quantities) != 1 or not 1 <= int(quantities[0]) <= 100000:
        raise HTTPException(422, "请提供一个目标市场与明确数量，例如：向美国出货 500 台")
    return {"market": markets[0], "quantity": int(quantities[0]),
            "sku": COMPANIES[company]["sku"], "sentence": sentence}


@app.post("/api/{company}/approvals", status_code=201)
def preview(company: Company, spec: ApprovalInput, request_key: idempotency.RequestKey = None):
    item = {"id": uuid4().hex, "kind": spec.kind, "status": "pending", "created": time.time()}
    with db(write=True) as conn:
        previous = idempotency.replay(conn, company, "approval", request_key, spec)
        if previous is not None:
            return previous
        if spec.kind in {"image", "video"}:
            if company != "hearth" or not spec.scene:
                raise HTTPException(422, "请选择 C 端营销场景")
            item["campaign"] = CAMPAIGNS[spec.scene]
        elif spec.kind == "order":
            if not spec.sentence:
                raise HTTPException(422, "请输入出海需求")
            draft = order_draft(company, spec.sentence)
            if spec.contact_id:
                draft["customer"] = orders.customer_snapshot(conn, company, spec.contact_id)
                linked = get(conn, draft["customer"].get("lead_id"), company, "lead")
                if linked and linked["market"] != draft["market"]:
                    raise HTTPException(422, "订单市场与潜客市场不一致")
            if spec.experiment_id:
                draft["experiment"] = orders.validate_experiment(
                    conn, company, spec.experiment_id, spec.offer_id, draft["market"], draft["sku"])
            item["order"] = draft
        elif spec.kind == "greet":
            lead = get(conn, spec.target, company, "lead")
            if not lead:
                raise HTTPException(404, "请选择检索结果中的真实潜客")
            item.update(recipient=lead["chat"], lead_id=lead["id"], text="Hi, I work with Horizon industrial cleaning equipment. "
                        "Are you evaluating floor-sweeping options for your facility?")
        else:
            contact = next((r for r in crm.contacts(company) if r["id"] == spec.target), None)
            if not contact or contact["segment"] not in {"light", "heavy"}:
                raise HTTPException(422, "联系人尚未到达运营触达间隔")
            lead = get(conn, contact["lead_id"], company, "lead") if contact["lead_id"] else None
            profile = connectors.platform_profile(contact["profile_url"]) if contact.get("profile_url") else None
            if not lead and not profile:
                raise HTTPException(422, "请关联潜客或录入公开渠道资料链接")
            item.update(recipient=lead["chat"] if lead else profile[2], contact_id=contact["id"],
                        lead_id=lead["id"] if lead else None, contact_updated=contact["updated"],
                        text=("Would a concise product specification help with your evaluation?"
                              if contact["segment"] == "light" else
                              "Are you still exploring this product category? If your priorities changed, we'd be glad to hear what matters now."))
        save(conn, item["id"], company, "approval", item, time.time())
        idempotency.remember(conn, company, "approval", request_key, spec, item["id"])
        return item


@app.get("/api/{company}/approvals")
def recent_approvals(company: Company):
    with db() as conn:
        rows = conn.execute("""SELECT id, json_extract(payload,'$.kind') AS kind,
                                     json_extract(payload,'$.status') AS status,
                                     json_extract(payload,'$.approved_at') AS approved_at
                              FROM records WHERE company=? AND kind='approval'
                                AND json_extract(payload,'$.kind') IN ('image','video','greet','followup')
                                AND json_extract(payload,'$.approved_at') IS NOT NULL
                              ORDER BY created DESC LIMIT 10""", (company,))
        return [dict(row) for row in rows]


@app.get("/api/{company}/approvals/{action_id}")
def approval_status(company: Company, action_id: str):
    with db() as conn:
        return require_approval(conn, company, action_id)


def require_approval(conn, company, action_id):
    item = get(conn, action_id, company, "approval")
    if not item:
        raise HTTPException(404, "授权草案不存在")
    return item


def check_dispatch(conn, company, item):
    key = item["id"]
    contact_id = item.get("contact_id")
    if contact_id:
        contact = get(conn, contact_id, company, "contact")
        if not contact or contact["updated"] != item["contact_updated"]:
            raise HTTPException(409, "客户记录已更新，请重新预览")
    existing = conn.execute("""
        SELECT 1 FROM records WHERE kind='approval' AND id<>? AND company=?
          AND (
            (json_extract(payload,'$.recipient')=? AND json_extract(payload,'$.text')=?
             AND json_extract(payload,'$.status') IN ('processing','needs_review'))
            OR (json_extract(payload,'$.contact_id')=?
                AND (json_extract(payload,'$.status') IN ('processing','needs_review')
                  OR (json_extract(payload,'$.contact_updated')=? AND json_extract(payload,'$.status')='sent')))
          ) LIMIT 1
    """, (key, company, item["recipient"], item["text"], contact_id, item.get("contact_updated"))).fetchone()
    if existing:
        raise HTTPException(409, "有相同授权正在处理或等待渠道对账")


@app.post("/api/{company}/approvals/{action_id}")
def decide(company: Company, action_id: str, decision: DecisionInput, response: Response,
           prefer: Annotated[str | None, Header()] = None):
    asynchronous = any(setting.strip().lower() == "respond-async" for setting in (prefer or "").split(","))
    now = time.time()
    with db(write=True) as conn:
        item = require_approval(conn, company, action_id)
        if item["status"] != "pending":
            if asynchronous and item["status"] == "processing":
                response.status_code = 202
            return item
        if decision.decision == "decline":
            item.update(status="declined")
            update(conn, action_id, item)
            return item
        if now - item.get("created", 0) > 1800:
            raise HTTPException(409, "授权预览已过期，请重新生成")
        if item["kind"] == "order":
            order, project = orders.create(conn, company, item, now)
            item.update(status="created", project=project, order_id=order["id"],
                        order_number=order["number"], approved_at=now)
            update(conn, action_id, item)
            return item
        is_message = item["kind"] in {"greet", "followup"}
        if is_message:
            check_dispatch(conn, company, item)
        jobs.enqueue(conn, action_id, company, "message" if is_message else "media", item, now)
        item.update(status="processing", approved_at=now)
        update(conn, action_id, item)
    if asynchronous:
        response.status_code = 202
        response.headers["Preference-Applied"] = "respond-async"
        return item
    if not is_message or os.getenv("TRANSEA_EMBEDDED_WORKERS", "1") == "1":
        if not jobs.run_one(action_id):
            # Preserve the response contract for existing synchronous clients of fast jobs.
            for _ in range(8):
                item = approval_status(company, action_id)
                if item["status"] != "processing":
                    return item
                time.sleep(0.125)
    return approval_status(company, action_id)


@app.post("/api/{company}/approvals/{action_id}/reconcile", status_code=202)
def reconcile_approval(company: Company, action_id: str, spec: Approved):
    if not os.getenv("TRANSEA_MESSAGE_STATUS_URL"):
        raise HTTPException(503, "尚未配置渠道回执查询地址")
    now = time.time()
    with db(write=True) as conn:
        item = require_approval(conn, company, action_id)
        if item["kind"] not in {"greet", "followup"} or item["status"] not in {"needs_review", "processing"}:
            raise HTTPException(409, "该授权不需要渠道对账")
        exists = conn.execute("SELECT state FROM jobs WHERE id=? AND kind='message'", (action_id,)).fetchone()
        if exists and exists["state"] != "done":
            return item
        if not exists:
            jobs.enqueue(conn, action_id, company, "message", item, now)
        if not exists or exists["state"] == "done":
            conn.execute("""UPDATE jobs SET state='queued', available=?, claim=NULL, lease_until=NULL,
                            recovery_checks=1, updated=? WHERE id=?""", (now, now, action_id))
        item.update(status="processing", delivery_state="reconciling")
        update(conn, action_id, item)
    return item


@app.get("/api/{company}/approvals/{action_id}/media")
def download(company: Company, action_id: str):
    with db() as conn:
        action = get(conn, action_id, company, "approval")
    if not action or action["status"] != "generated":
        raise HTTPException(404, "素材不存在")
    folder = (var_path() / "media" / action_id).resolve()
    file = (folder / action.get("artifact", action["filename"])).resolve()
    if not file.is_relative_to(folder) or not file.is_file():
        raise HTTPException(404, "素材文件不存在")
    return FileResponse(file, filename=action["filename"])


@app.get("/api/{company}/workflow")
def projects(company: Company):
    with db() as conn:
        return {"nodes": list(workflow.durations(conn, company, time.time())),
                "projects": listing(conn, company, "project", 200)}


@app.post("/api/{company}/workflow", status_code=201)
def create_project(company: Company, spec: ProjectInput):
    return workflow.create(company, spec.title, spec.owners, spec.factor, spec.cooldown_hours,
                           spec.clock, spec.timezone if spec.clock == 'business' else 'UTC')


@app.post("/api/{company}/workflow/nodes/{node_id}/complete")
def complete(company: Company, node_id: str):
    return workflow.complete(company, node_id, guard=orders.require_milestone)


@app.put("/api/{company}/workflow/nodes/{node_id}/wait")
def wait_on_node(company: Company, node_id: str, spec: WaitInput):
    return workflow.set_wait(company, node_id, spec.waiting, spec.reason)


@app.get("/api/{company}/notifications")
def notifications(company: Company, owner: Short | None = None):
    return workflow.inbox(company, owner)


@app.put("/api/{company}/notifications/{notification_id}/read")
def read_notification(company: Company, notification_id: str):
    return workflow.mark_read(company, notification_id)


@app.get("/api/supply/plan")
def supply_plan():
    return connectors.supply()


class SupplyDecision(Input):
    snapshotId: Short
    scenarioId: Literal["A", "B", "WAIT"]
    approved: Literal[True]


@app.post("/api/supply/decisions")
def supply_decision(spec: SupplyDecision):
    return connectors.supply_decision(spec.model_dump(exclude={"approved"}))


@app.post("/api/evaluate")
def cost(scenario: Scenario):
    return evaluate(scenario)
