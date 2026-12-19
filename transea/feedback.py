"""Evidence-backed sales outcomes for price comparisons and lead prioritization."""
from collections import Counter, defaultdict
import time

from fastapi import HTTPException

from . import orders
from .catalog import COMPANIES
from .store import get

KINDS = ("reply", "qualified_inquiry", "quote_accepted", "converted")
SIGNAL_WEIGHT = {"reply": 1, "qualified_inquiry": 3, "quote_accepted": 5, "converted": 8}
HISTORY_SECONDS = 90 * 86400


def save_event(conn, company, spec):
    event = spec.model_dump(mode="python")
    event["occurred"] = event.pop("occurred_at").timestamp()
    if event["occurred"] > time.time():
        raise HTTPException(422, "反馈时间不能晚于当前时间")
    requested = validate_references(conn, company, event)
    row = conn.execute("SELECT * FROM feedback WHERE company=? AND event_id=?",
                       (company, requested["event_id"])).fetchone()
    if row:
        if any(row[field] != value for field, value in requested.items()):
            raise HTTPException(409, "反馈事件编号已被其他记录使用")
        return dict(row)
    if requested["experiment"] and requested["kind"] != "price_presented":
        exposure = conn.execute("""SELECT 1 FROM feedback WHERE company=? AND experiment=? AND offer=?
                                    AND contact=? AND kind='price_presented' AND occurred<=?""",
                                (company, requested["experiment"], requested["offer"], requested["contact"],
                                 requested["occurred"])).fetchone()
        if exposure is None:
            raise HTTPException(422, "请先归档该客户实际收到的报价")
    conn.execute("""INSERT INTO feedback(company,event_id,market,kind,occurred,contact,lead,order_id,
                                         experiment,offer,evidence,actor)
                    VALUES (:company,:event_id,:market,:kind,:occurred,:contact,:lead,:order_id,
                            :experiment,:offer,:evidence,:actor)""", requested)
    return requested


def validate_references(conn, company, event):
    order = orders.find(conn, company, event["order_id"]) if event["order_id"] else None
    market, contact_id, lead_id = event["market"], event["contact"], event["lead"]
    if order:
        if order["market"] != market:
            raise HTTPException(422, "出海单市场与反馈不一致")
        buyer = order.get("customer")
        if buyer:
            if (contact_id and contact_id != buyer["id"]) or (lead_id and lead_id != buyer["lead_id"]):
                raise HTTPException(422, "出海单客户与反馈不一致")
            contact_id, lead_id = buyer["id"], buyer["lead_id"]
        linked = order.get("experiment")
        if linked:
            if event["experiment"] and (event["experiment"], event["offer"]) != (linked["experiment_id"], linked["offer_id"]):
                raise HTTPException(422, "出海单已关联其他报价组合")
            event["experiment"], event["offer"] = linked["experiment_id"], linked["offer_id"]
        event["order_id"] = order["id"]
    if contact_id:
        contact = get(conn, contact_id, company, "contact")
        if contact is None:
            raise HTTPException(404, "反馈联系人不存在")
        if lead_id and contact["lead_id"] != lead_id and not (order and order.get("customer")):
            raise HTTPException(422, "反馈联系人与潜客关联不一致")
        lead_id = lead_id or contact["lead_id"]
    if lead_id:
        lead = get(conn, lead_id, company, "lead")
        if not lead or lead["market"] != market:
            raise HTTPException(422, "反馈潜客市场或企业不匹配")
    if not (contact_id or lead_id):
        raise HTTPException(422, "请关联真实联系人或潜客")
    if event["kind"] == "converted" and (not order or not order["evidence"].get("sales")):
        raise HTTPException(422, "成交反馈需要一张带销售确认凭证的出海单")
    if bool(event["experiment"]) != bool(event["offer"]):
        raise HTTPException(422, "价格反馈需同时提供预演编号和报价组合")
    if event["kind"] == "price_presented" and not event["experiment"]:
        raise HTTPException(422, "记录实际报价需指定报价组合")
    if event["experiment"]:
        if not contact_id:
            raise HTTPException(422, "报价比较按真实联系人统计")
        orders.validate_experiment(conn, company, event["experiment"], event["offer"], market, COMPANIES[company]["sku"])
    return event | {"company": company, "contact": contact_id, "lead": lead_id}


def record_outreach(conn, company, approval, receipt, now):
    lead_id = approval.get("lead_id")
    if not lead_id:
        return
    lead = get(conn, lead_id, company, "lead")
    if not lead:
        return
    conn.execute("""INSERT INTO feedback (company,event_id,market,kind,occurred,contact,lead,evidence,actor)
                    VALUES (?, ?, ?, 'outreach', ?, ?, ?, ?, 'message_gateway')
                    ON CONFLICT(company,event_id) DO NOTHING""",
                 (company, "outreach-" + approval["id"], lead["market"], now, approval.get("contact_id"),
                  lead_id, receipt))


def rank(conn, company, market, candidates, now=None):
    now = time.time() if now is None else now
    if not candidates:
        return []
    ids = [lead["id"] for lead in candidates]
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(f"""SELECT lead,kind,COUNT(*) AS count FROM feedback
                            WHERE company=? AND market=? AND occurred>=? AND occurred<=?
                              AND lead IN ({placeholders}) GROUP BY lead,kind""",
                        (company, market, now - HISTORY_SECONDS, now, *ids))
    evidence = defaultdict(dict)
    for row in rows:
        evidence[row["lead"]][row["kind"]] = row["count"]
    scored = []
    for lead in candidates:
        signals = evidence[lead["id"]]
        bonus = max((SIGNAL_WEIGHT.get(kind, 0) for kind in signals), default=0)
        base = lead.get("match_score", lead["score"])
        scored.append(lead | {"match_score": base, "score": base + bonus, "feedback_score": bonus,
                              "feedback_counts": signals})
    return sorted(scored, key=lambda row: (-row["score"], -row["match_score"], row["source"]))


def metrics(conn, company, market, since, until, experiment=None):
    rows = conn.execute("""SELECT * FROM feedback WHERE company=? AND market=? AND occurred>=? AND occurred<=?
                           AND (? IS NULL OR experiment=?) ORDER BY occurred, event_id""",
                        (company, market, since, until, experiment, experiment)).fetchall()
    prices = defaultdict(lambda: defaultdict(set))
    leads = defaultdict(set)
    observed = Counter()
    for row in rows:
        observed[row["kind"]] += 1
        if row["lead"]:
            leads[row["kind"]].add(row["lead"])
        if row["experiment"]:
            prices[(row["experiment"], row["offer"])][row["kind"]].add(row["contact"])
    summaries = []
    for (run, variant), groups in sorted(prices.items()):
        quoted = groups.get("price_presented", set())
        summary = {"experiment_id": run, "offer_id": variant, "quoted_contacts": len(quoted)}
        for kind in KINDS:
            hits = len(groups[kind] & quoted)
            summary[kind] = hits
            summary[kind + "_rate"] = round(hits / len(quoted), 4) if quoted else None
        summaries.append(summary)
    contacted = leads.get("outreach", set())
    lead_summary = {"contacted_leads": len(contacted)}
    for kind in KINDS:
        lead_summary[kind] = len(leads[kind])
        lead_summary[kind + "_rate"] = round(len(leads[kind] & contacted) / len(contacted), 4) if contacted else None
    return {"market": market, "from": since, "to": until, "event_counts": observed,
            "price_offers": summaries, "lead_funnel": lead_summary}
