"""Trace an export order and collect structured, evidence-backed sales outcomes."""
from datetime import date
import time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, Field, model_validator

from . import connectors, feedback, orders
from .api_contract import Company, Input, Long, Market, Short
from .store import db, get, listing

router = APIRouter(prefix="/api/{company}")


class EvidenceInput(Input):
    event_id: Short
    expected_revision: int = Field(ge=1)
    actor: Short


class SalesEvidence(EvidenceInput):
    kind: Literal["sales"]
    confirmation_ref: Short
    notes: Long


class ComplianceEvidence(EvidenceInput):
    kind: Literal["compliance"]
    clearance_ref: Short
    notes: Long
    assessment_id: Short | None = None
    assessment_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_version(self):
        if bool(self.assessment_id) != bool(self.assessment_version):
            raise ValueError("请同时提供 hegui 评估编号和版本")
        return self


class SupplyEvidence(EvidenceInput):
    kind: Literal["supply"]
    plan_ref: Short
    source_system: Short
    expected_ship_on: date
    simulated: Literal[False]


class DeliveryEvidence(EvidenceInput):
    kind: Literal["delivery"]
    delivery_ref: Short
    delivered_at: AwareDatetime
    notes: Long


class SupplySync(EvidenceInput):
    approved: Literal[True]


Evidence = Annotated[SalesEvidence | ComplianceEvidence | SupplyEvidence | DeliveryEvidence, Field(discriminator="kind")]


class FeedbackInput(Input):
    event_id: Short
    kind: Literal["outreach", "price_presented", "reply", "qualified_inquiry", "quote_accepted", "converted"]
    market: Market
    occurred_at: AwareDatetime
    contact: Short | None = None
    lead: Short | None = None
    order_id: Short | None = None
    experiment: Short | None = None
    offer: Short | None = None
    evidence: Long
    actor: Short


@router.get("/orders")
def list_orders(company: Company, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    with db() as conn:
        return listing(conn, company, "order", limit)


@router.get("/orders/{order_id}")
def get_order(company: Company, order_id: str):
    with db() as conn:
        return orders.details(conn, company, order_id)


def compliance_source(conn, order, spec):
    if spec.assessment_id is None:
        return {"source": "reviewer_record"}
    assessment = get(conn, spec.assessment_id, order["company"], "assessment")
    if not assessment or assessment["market"] != order["market"]:
        raise HTTPException(422, "合规评估与出海单企业或市场不一致")
    from hegui.backend.main import read
    report = read(assessment["report"]["id"])
    if report["version"] != spec.assessment_version:
        raise HTTPException(409, "hegui 方案版本已更新，请重新复核")
    cards = report.get("cards", [])
    if not cards or any(card.get("status") == "已确认不符合" for card in cards):
        raise HTTPException(422, "评估暂无合规证据或仍存在明确不符合，请先完成整改")
    return {"source": "hegui_review", "hegui_id": report["id"], "conclusion": report["conclusion"]}


@router.post("/orders/{order_id}/evidence")
def add_evidence(company: Company, order_id: str, spec: Evidence):
    evidence = spec.model_dump(mode="json", exclude={"event_id", "expected_revision", "kind"})
    with db(write=True) as conn:
        order = orders.find(conn, company, order_id)
        if orders.repeated_evidence(conn, order, spec.kind, spec.event_id, spec.expected_revision, evidence):
            stored = get(conn, orders.evidence_id(order["id"], spec.event_id), company, "order_evidence")
            if spec.kind == "supply" and stored["fields"]["source"] != "operator_record":
                raise HTTPException(409, "此凭证提交编号已用于排程同步")
            return order
        if spec.kind == "sales":
            if not order["customer"]:
                raise HTTPException(422, "请从带联系人快照的授权创建可追踪试单")
        elif spec.kind == "compliance":
            evidence.update(compliance_source(conn, order, spec))
        elif spec.kind == "supply":
            evidence["source"] = "operator_record"
        elif spec.delivered_at.timestamp() > time.time():
            raise HTTPException(422, "交付时间不能晚于当前时间")
        if spec.kind == "delivery" and order["mode"] == "tracked" and "supply" not in order["evidence"]:
            raise HTTPException(409, "请先归档排程凭证")
        return orders.record(conn, order, spec.kind, spec.event_id, spec.expected_revision, evidence)


@router.post("/orders/{order_id}/supply-sync")
def sync_supply(company: Company, order_id: str, spec: SupplySync):
    with db() as conn:
        order = orders.find(conn, company, order_id)
        if orders.repeated_evidence(conn, order, "supply", spec.event_id, spec.expected_revision,
                                    {"source": "supply_gateway", "actor": spec.actor}):
            return order
    if order["revision"] != spec.expected_revision:
        raise HTTPException(409, "出海单已有新版本，请刷新再读取排程")
    actual = connectors.tracked_supply(order)
    try:
        evidence = SupplyEvidence(kind="supply", event_id=spec.event_id,
                                  expected_revision=spec.expected_revision, actor=spec.actor,
                                  simulated=False, **actual)
    except ValueError:
        raise HTTPException(502, "排程回执缺少有效的来源、计划编号或日期") from None
    fields = evidence.model_dump(mode="json", exclude={"event_id", "expected_revision", "kind"})
    with db(write=True) as conn:
        order = orders.find(conn, company, order_id)
        return orders.record(conn, order, "supply", spec.event_id, spec.expected_revision,
                             fields | {"source": "supply_gateway"})


@router.post("/feedback", status_code=201)
def add_feedback(company: Company, spec: FeedbackInput):
    with db(write=True) as conn:
        return feedback.save_event(conn, company, spec)


@router.get("/feedback/events")
def feedback_events(company: Company, market: Market = "US",
                    limit: Annotated[int, Query(ge=1, le=200)] = 50,
                    offset: Annotated[int, Query(ge=0)] = 0):
    with db() as conn:
        rows = conn.execute("""SELECT * FROM feedback WHERE company=? AND market=?
                               ORDER BY occurred DESC, event_id LIMIT ? OFFSET ?""",
                            (company, market, limit, offset))
        return [dict(row) for row in rows]


@router.get("/feedback")
def outcomes(company: Company, market: Market = "US", days: Annotated[int, Query(ge=1, le=365)] = 90,
             experiment_id: Short | None = None):
    now = time.time()
    with db() as conn:
        if experiment_id:
            job = get(conn, experiment_id, company, "simulation")
            if not job or job.get("market", job.get("result", {}).get("market")) != market:
                raise HTTPException(404, "该市场没有这条预演记录")
        return feedback.metrics(conn, company, market, now-days*86400, now, experiment_id)
