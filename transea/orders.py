"""Order-level trace across sales, compliance, planning and delivery."""
import json
import time
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException

from . import workflow
from .store import db, get, save, update

STAGE_EVIDENCE = {"sales": "sales", "compliance": "compliance",
                  "purchase": "supply", "delivery": "delivery"}


def find(conn, company, order_id):
    key = order_id[3:].lower() if order_id.upper().startswith("TR-") else order_id
    order = get(conn, key, company, "order")
    if order is None:
        raise HTTPException(404, "出海单不存在")
    return order


def customer_snapshot(conn, company, contact_id):
    contact = get(conn, contact_id, company, "contact")
    if not contact:
        raise HTTPException(404, "联系人不存在")
    return {"id": contact_id, "name": contact["name"], "sales_owner": contact["sales_owner"],
            "lead_id": contact.get("lead_id"), "requirements": contact["requirements"],
            "messages": [turn for turn in contact["messages"] if turn["role"] == "customer"],
            "version": contact["updated"]}


def validate_experiment(conn, company, experiment, offer, market, sku):
    run = get(conn, experiment, company, "simulation")
    result = run.get("result", {}) if run else {}
    if result.get("market") != market or result.get("sku") != sku:
        raise HTTPException(422, "价格预演的企业、市场或 SKU 与当前记录不符")
    selected = next((entry for entry in result.get("offers", []) if entry["id"] == offer), None)
    if selected is None:
        raise HTTPException(422, "价格预演中没有该报价组合")
    return {"experiment_id": experiment, "offer_id": offer, "price": selected["price"],
            "currency": selected["currency"], "source": result["source"]}


def create(conn, company, approval, now):
    draft = approval["order"]
    if draft.get("customer"):
        current = customer_snapshot(conn, company, draft["customer"]["id"])
        if current["version"] != draft["customer"]["version"]:
            raise HTTPException(409, "客户资料已更新，请重新预览出海单")
    key = uuid4().hex
    project = workflow.create_in_transaction(
        conn, company, f'{draft["market"]} · {draft["sku"]} × {draft["quantity"]}', {}, 1.5, 24,
        now, order_id=key,
    )
    order = {"id": key, "number": "TR-" + key.upper(), "approval_id": key, "project_id": project["id"],
             "company": company, "market": draft["market"], "sku": draft["sku"], "quantity": draft["quantity"],
             "sentence": draft["sentence"], "mode": "tracked" if draft.get("customer") else "local",
             "customer": draft.get("customer"), "experiment": draft.get("experiment"),
             "revision": 1, "created": now, "evidence": {}}
    save(conn, key, company, "order", order, now)
    return order, project


def migrate_legacy():
    """Link prior one-sentence approvals to their existing projects without reopening them."""
    with db(write=True) as conn:
        rows = conn.execute("""
            SELECT a.* FROM records a WHERE a.kind='approval'
              AND json_extract(a.payload,'$.kind')='order' AND json_extract(a.payload,'$.status')='created'
              AND NOT EXISTS (SELECT 1 FROM records o WHERE o.kind='order'
                             AND o.id=json_extract(a.payload,'$.order_id'))
        """).fetchall()
        for row in rows:
            approval = json.loads(row["payload"])
            original = approval["order"]
            project = get(conn, approval["project"]["id"], row["company"], "project")
            if not project:
                continue
            # Legacy approvals already use their own record ID; keep a distinct order record ID.
            key = uuid5(NAMESPACE_URL, "transea:legacy-order:" + approval["id"]).hex
            order = {"id": key, "number": "TR-" + key.upper(), "approval_id": approval["id"],
                     "project_id": project["id"], "company": row["company"], "mode": "local",
                     "market": original["market"], "sku": original["sku"], "quantity": original["quantity"],
                     "sentence": original["sentence"], "customer": None, "experiment": None,
                     "revision": 1, "created": approval.get("approved_at", row["created"]), "evidence": {}}
            save(conn, key, row["company"], "order", order, order["created"])
            project["order_id"] = key
            approval["order_id"] = key
            approval["order_number"] = order["number"]
            approval["project"] = project
            update(conn, project["id"], project)
            update(conn, approval["id"], approval)


def evidence_id(order_id, event_id):
    return uuid5(NAMESPACE_URL, f"transea:order-evidence:{order_id}:{event_id}").hex


def repeated_evidence(conn, order, kind, event_id, revision, fields):
    existing = get(conn, evidence_id(order["id"], event_id), order["company"], "order_evidence")
    if not existing:
        return False
    if (existing["kind"] != kind or existing["revision"] != revision + 1
            or any(existing["fields"].get(key) != value for key, value in fields.items())):
        raise HTTPException(409, "此凭证提交编号已用于另一条记录")
    return True


def record(conn, order, kind, event_id, revision, fields):
    key = evidence_id(order["id"], event_id)
    existing = get(conn, key, order["company"], "order_evidence")
    if existing:
        repeated_evidence(conn, order, kind, event_id, revision, fields)
        return order
    if order["revision"] != revision:
        raise HTTPException(409, "出海单已有新版本，请刷新再提交")
    stage = next(stage for stage, evidence in STAGE_EVIDENCE.items() if evidence == kind)
    done = conn.execute("SELECT finished FROM nodes WHERE project=? AND stage=?",
                        (order["project_id"], stage)).fetchone()
    if done and done["finished"] is not None:
        raise HTTPException(409, "对应节点已完成，凭证版本已锁定")
    now = time.time()
    snapshot = {"id": key, "order_id": order["id"], "event_id": event_id, "kind": kind,
                "fields": fields, "created": now, "revision": revision + 1}
    save(conn, key, order["company"], "order_evidence", snapshot, now)
    order["revision"] += 1
    order["evidence"][kind] = snapshot
    update(conn, order["id"], order)
    return order


def details(conn, company, order_id):
    order = find(conn, company, order_id)
    nodes = list(workflow.durations(conn, company, time.time(), order["project_id"]))
    rows = conn.execute("""SELECT payload FROM records WHERE company=? AND kind='order_evidence'
                           AND json_extract(payload,'$.order_id')=?
                           ORDER BY json_extract(payload,'$.revision')""", (company, order["id"]))
    return order | {"nodes": nodes, "milestones": [json.loads(row["payload"]) for row in rows],
                    "status": "delivered" if nodes and all(n["state"] == "done" for n in nodes) else "in_progress"}


def require_milestone(conn, node):
    project = get(conn, node["project"], node["company"], "project")
    if not project or not project.get("order_id") or node["stage"] not in STAGE_EVIDENCE:
        return
    order = find(conn, node["company"], project["order_id"])
    kind = STAGE_EVIDENCE[node["stage"]]
    if order["mode"] == "tracked" and kind not in order["evidence"]:
        raise HTTPException(409, f'请先归档{workflow.STAGE_NAMES[node["stage"]]}凭证')
