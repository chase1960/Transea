"""Transea platform API and single-process development runtime."""
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Thread
from typing import Annotated, Literal
from uuid import uuid4
import json
import logging
import os
import re
import subprocess
import sys
import time

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from engineering.domain import ROOT, Scenario, evaluate
from . import connectors, crm, research, workflow
from .catalog import CAMPAIGNS, COMPANIES, MARKETS
from .store import database_path, db, get, initialize, listing, save, update

log = logging.getLogger(__name__)
SITE = ROOT / "frontend"
Market = Literal["US", "DE", "GB"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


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


class OrderInput(Input):
    sentence: Long


class Approved(Input):
    approved: Literal[True]


class ApprovalInput(Input):
    kind: Literal["greet", "followup", "image", "video", "order"]
    target: Short | None = None
    scene: Literal["solo", "family", "shop"] | None = None
    sentence: Long | None = None


class DecisionInput(Input):
    decision: Literal["approve", "decline"]


def owner_company(company: str):
    if company not in COMPANIES:
        raise HTTPException(404, "企业不存在")
    return company


Company = Annotated[str, Depends(owner_company)]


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
    stop = Event()
    hegui_stop = Event()
    collector = None
    if os.getenv("TRANSEA_HEGUI_AUTO_COLLECT") == "1":
        from hegui.backend.collection import loop
        collector = Thread(target=loop, args=(hegui_stop,), daemon=True, name="hegui-monitoring")
        collector.start()
    worker = Thread(target=timer, args=(stop,), name="workflow-reminders", daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        hegui_stop.set()
        worker.join(timeout=2)
        if collector:
            collector.join(timeout=2)


app = FastAPI(title="Transea 出海增长 API", version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=SITE), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(SITE / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "database": "sqlite", "mode": "local",
            "search_configured": bool(os.getenv("TRANSEA_SEARCH_KEY")),
            "message_gateway": bool(os.getenv("TRANSEA_MESSAGE_WEBHOOK"))}


@app.get("/api/companies")
def companies():
    return {"companies": list(COMPANIES.values()), "markets": MARKETS}


def job_result(company, job_id, spec):
    folder = var_path() / "simulations" / job_id
    try:
        folder.mkdir(parents=True, exist_ok=True)
        input_file = folder / "input.json"
        output = folder / "result.json"
        input_file.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        with (folder / "worker.log").open("wb") as log_stream:
            subprocess.run([sys.executable, "-m", "transea.simulation_worker", str(input_file), str(output)],
                           cwd=ROOT, stdout=log_stream, stderr=subprocess.STDOUT,
                           check=True, timeout=480)
        result = json.loads(output.read_text(encoding="utf-8"))
        job = {"id": job_id, "status": result["status"], "result": result}
    except (OSError, subprocess.SubprocessError, ValueError):
        job = {"id": job_id, "status": "failed", "detail": "请检查 TinyTroupe 依赖、模型凭据和本地任务日志"}
    with db(write=True) as conn:
        update(conn, job_id, job)


@app.get("/api/{company}/research/archive")
def archives(company: Company):
    return research.archived() if company == "hearth" else {"source": "none", "profiles": [], "offers": []}


@app.post("/api/{company}/research/jobs", status_code=202)
def start_simulation(company: Company, spec: SimInput, tasks: BackgroundTasks):
    now = time.time()
    entry = {"id": uuid4().hex, "status": "running", "started": now, "market": spec.market}
    with db(write=True) as conn:
        running = next((j for j in listing(conn, company, "simulation")
                        if j["status"] == "running" and now - j["started"] < 510), None)
        if running:
            raise HTTPException(409, "该企业已有进行中的市场预演")
        save(conn, entry["id"], company, "simulation", entry, now)
    payload = {"company": company, "market": spec.market,
               "offers": [{"id": f"offer_{i + 1}", "price": price} for i, price in enumerate(spec.prices)]}
    tasks.add_task(job_result, company, entry["id"], payload)
    return entry


@app.get("/api/{company}/research/jobs")
def simulations(company: Company):
    now = time.time()
    with db() as conn:
        jobs = listing(conn, company, "simulation", 20)
    return [j | {"status": "interrupted"} if j["status"] == "running" and now - j["started"] >= 510
            else j for j in jobs]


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
        leads = [lead for lead in leads if lead]
    search_runs = sorted(leads, key=lambda row: (-row["score"], row["source"]))
    return {"leads": search_runs[:5],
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
            item.update(id=key, market=spec.market, found=now)
            if get(conn, key, company, "lead"):
                update(conn, key, item)
            else:
                save(conn, key, company, "lead", item, now)
        save(conn, uuid4().hex, company, "lead_search", {"market":spec.market,"ids":[row["id"] for row in rows]}, now)
    return rows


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
def add_contact(company: Company, contact: ContactInput):
    result = crm.save_contact(company, contact)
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
def preview(company: Company, spec: ApprovalInput):
    item = {"id": uuid4().hex, "kind": spec.kind, "status": "pending", "created": time.time()}
    with db(write=True) as conn:
        if spec.kind in {"image", "video"}:
            if company != "hearth" or not spec.scene:
                raise HTTPException(422, "请选择 C 端营销场景")
            item["campaign"] = CAMPAIGNS[spec.scene]
        elif spec.kind == "order":
            if not spec.sentence:
                raise HTTPException(422, "请输入出海需求")
            item["order"] = order_draft(company, spec.sentence)
        elif spec.kind == "greet":
            lead = get(conn, spec.target, company, "lead")
            if not lead:
                raise HTTPException(404, "请选择检索结果中的真实潜客")
            item.update(recipient=lead["chat"], text="Hi, I work with Horizon industrial cleaning equipment. "
                        "Are you evaluating floor-sweeping options for your facility?")
        else:
            contact = next((r for r in crm.contacts(company) if r["id"] == spec.target), None)
            if not contact or contact["segment"] not in {"light", "heavy"}:
                raise HTTPException(422, "联系人尚未到达运营触达间隔")
            lead = get(conn, contact["lead_id"], company, "lead") if contact["lead_id"] else None
            profile = connectors.platform_profile(contact["profile_url"]) if contact.get("profile_url") else None
            if not lead and not profile:
                raise HTTPException(422, "请关联潜客或录入公开渠道资料链接")
            item.update(recipient=lead["chat"] if lead else profile[2], contact_id=contact["id"], contact_updated=contact["updated"],
                        text=("Would a concise product specification help with your evaluation?"
                              if contact["segment"] == "light" else
                              "Are you still exploring this product category? If your priorities changed, we'd be glad to hear what matters now."))
        return save(conn, item["id"], company, "approval", item, time.time())


@app.post("/api/{company}/approvals/{action_id}")
def decide(company: Company, action_id: str, decision: DecisionInput):
    with db(write=True) as conn:
        item = get(conn, action_id, company, "approval")
        if not item:
            raise HTTPException(404, "授权草案不存在")
        if item["status"] != "pending":
            return item
        if decision.decision == "decline":
            item.update(status="declined")
            update(conn, action_id, item)
            return item
        if time.time() - item.get("created", 0) > 1800:
            raise HTTPException(409, "授权预览已过期，请重新生成")
        if item["kind"] == "order":
            order = item["order"]
            label = f'{order["market"]} · {order["sku"]} × {order["quantity"]}'
            project = workflow.create_in_transaction(conn, company, label, {}, 1.5, 24, time.time())
            item.update(status="created", project=project, approved_at=time.time())
            update(conn, action_id, item)
            return item
        if item["kind"] == "followup":
            contact = get(conn, item["contact_id"], company, "contact")
            if not contact or contact["updated"] != item["contact_updated"]:
                raise HTTPException(409, "客户记录已更新，请重新预览")
            claimed = conn.execute("""SELECT 1 FROM records WHERE kind=\'approval\' AND id<>?
                AND company=? AND json_extract(payload, \'$.contact_id\')=?
                AND json_extract(payload, \'$.contact_updated\')=?
                AND json_extract(payload, \'$.status\') IN (\'processing\',\'sent\')""",
                (action_id, company, item["contact_id"], item["contact_updated"])).fetchone()
            if claimed:
                raise HTTPException(409, "该客户已有发送中的授权")
        item.update(status="processing", approved_at=time.time())
        update(conn, action_id, item)
    try:
        if item["kind"] in {"image", "video"}:
            result = connectors.media(item, var_path() / "media" / action_id)
        else:
            result = connectors.dispatch(item)
    except HTTPException as exc:
        result = {"status": "failed", "detail": exc.detail}
    except Exception:
        log.exception("Approved action failed")
        result = {"status": "failed", "detail": "执行失败，请查看本地服务日志"}
    with db(write=True) as conn:
        item.update(result)
        if item["kind"] == "followup" and item["status"] == "sent":
            contact = get(conn, item["contact_id"], company, "contact")
            if contact and contact["updated"] == item["contact_updated"]:
                contact.update(last_contact=datetime.now(timezone.utc).isoformat(), updated=time.time())
                update(conn, contact["id"], contact)
        update(conn, action_id, item)
    return item


@app.get("/api/{company}/approvals/{action_id}/media")
def download(company: Company, action_id: str):
    with db() as conn:
        action = get(conn, action_id, company, "approval")
    if not action or action["status"] != "generated":
        raise HTTPException(404, "素材不存在")
    file = var_path() / "media" / action_id / action["filename"]
    if not file.is_file():
        raise HTTPException(404, "素材文件不存在")
    return FileResponse(file, filename=file.name)


@app.get("/api/{company}/workflow")
def projects(company: Company):
    with db() as conn:
        return {"nodes": list(workflow.durations(conn, company, time.time())),
                "projects": listing(conn, company, "project", 200)}


@app.post("/api/{company}/workflow", status_code=201)
def create_project(company: Company, spec: ProjectInput):
    return workflow.create(company, spec.title, spec.owners, spec.factor, spec.cooldown_hours)


@app.post("/api/{company}/workflow/nodes/{node_id}/complete")
def complete(company: Company, node_id: str):
    return workflow.complete(company, node_id)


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
