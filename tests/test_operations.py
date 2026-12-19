"""Recovery, audit continuity, SLA scheduling, and real-evidence regressions."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import json
import time

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from transea import connectors, jobs, orders, workflow
from transea.app import app
from transea.store import database_path, db, initialize, save


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSEA_PLATFORM_DB", str(tmp_path / "platform.sqlite3"))
    monkeypatch.setenv("TRANSEA_DB", str(tmp_path / "hegui.sqlite3"))
    monkeypatch.setenv("TRANSEA_EMBEDDED_WORKERS", "0")
    monkeypatch.delenv("TRANSEA_HEGUI_AUTO_COLLECT", raising=False)
    monkeypatch.delenv("TRANSEA_MESSAGE_WEBHOOK", raising=False)
    monkeypatch.delenv("TRANSEA_MESSAGE_STATUS_URL", raising=False)
    with TestClient(app) as browser:
        yield browser


def contact(client, company="sweep", lead=None, text="I am ready to order 500 units. Budget USD 6500."):
    now = datetime.now(timezone.utc)
    response = client.post(f"/api/{company}/contacts", json={
        "name": "Trial buyer", "lead_id": lead, "sales_owner": "Taylor",
        "last_contact": (now - timedelta(days=8)).isoformat(),
        "messages": [{"role": "customer", "text": text}],
    })
    assert response.status_code == 201, response.text
    return response.json()


def order_with_buyer(client, company="sweep", experiment=None):
    buyer = contact(client, company)
    base = f"/api/{company}/approvals"
    spec = {"kind":"order", "sentence":"向美国出货 500 台", "contact_id":buyer["id"]}
    if experiment:
        spec.update(experiment_id=experiment, offer_id="offer_1")
    draft = client.post(base, json=spec)
    assert draft.status_code == 201, draft.text
    result = client.post(base+"/"+draft.json()["id"],json={"decision":"approve"})
    assert result.status_code == 200, result.text
    return result.json(), buyer


def test_tracked_order_links_evidence_and_bounds_stage_completion(client, monkeypatch):
    created, buyer = order_with_buyer(client)
    base = "/api/sweep/orders/" + created["order_number"]
    get_order = lambda: client.get(base).json()
    assert get_order()["customer"]["messages"] == buyer["messages"]
    assert get_order()["mode"] == "tracked"
    assert client.get(base.replace("/sweep/", "/hearth/")).status_code == 404

    def complete(stage):
        node = next(node for node in get_order()["nodes"] if node["stage"] == stage)
        return client.post("/api/sweep/workflow/nodes/"+node["id"]+"/complete")

    assert complete("discovery").status_code == 200
    assert complete("compliance").status_code == 409
    evidence = {"kind":"compliance","clearance_ref":"review-US-001","notes":"Reviewer signed dossier",
                "event_id":"clearance-1","expected_revision":1,"actor":"Compliance"}
    assert client.post(base+"/evidence",json=evidence).json()["revision"] == 2
    assert client.post(base+"/evidence",json=evidence).json()["revision"] == 2
    assert client.post(base+"/evidence",json=evidence | {"notes":"Changed notes"}).status_code == 409
    assert complete("compliance").status_code == 200
    assert complete("sales").status_code == 409
    assert client.post(base+"/evidence",json={"kind":"sales","event_id":"signed-sale","expected_revision":2,
        "actor":"Taylor","confirmation_ref":"CRM-5500","notes":"Buyer signed the quotation"}).status_code == 200
    assert complete("sales").status_code == 200
    assert complete("purchase").status_code == 409
    monkeypatch.setenv("TRANSEA_ORDER_SUPPLY_URL", "https://planning.example.test/lookup")
    actual = {"order_number":"wrong", "sku":"SW-PRO-DEMO", "market":"US", "quantity":500,
              "status":"scheduled", "simulated":False, "plan_ref":"MRP-500", "source_system":"ERP",
              "expected_ship_on":"2027-04-01"}
    monkeypatch.setattr(connectors, "request", lambda *args, **kwargs: actual)
    sync = {"event_id":"plan-1","expected_revision":3,"actor":"Planner","approved":True}
    assert client.post(base+"/supply-sync",json=sync).status_code == 502
    actual["order_number"] = created["order_number"]
    response = client.post(base+"/supply-sync",json=sync)
    assert response.status_code == 200, response.text
    assert response.json()["evidence"]["supply"]["fields"]["plan_ref"] == "MRP-500"
    assert complete("purchase").status_code == 200
    assert complete("delivery").status_code == 409
    assert client.post(base+"/evidence",json={"kind":"delivery","event_id":"delivery-1","expected_revision":4,
        "actor":"Logistics","delivery_ref":"carrier-signed-900","notes":"Signed receipt scanned",
        "delivered_at":(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()}).status_code == 200
    assert complete("delivery").status_code == 200
    result = get_order()
    assert result["status"] == "delivered"
    assert [x["kind"] for x in result["milestones"]] == ["compliance", "sales", "supply", "delivery"]


def test_simulation_resumes_with_a_new_lease_after_restart(client):
    opened = client.post("/api/hearth/research/jobs", json={"market":"US","prices":[50,70],"approved":True})
    assert opened.status_code == 202
    id_ = opened.json()["id"]
    first = jobs.claim_job(id_)
    assert first["attempts"] == 1
    assert client.post("/api/hearth/research/jobs", json={"market":"US","prices":[25,45],"approved":True}).status_code == 409
    with TestClient(app) as restarted:
        second = jobs.claim_job(id_, now=time.time()+jobs.LEASE_SECONDS+1)
        assert second["attempts"] == 2
        assert json.loads(second["payload"])["offers"][0]["price"] == 50
        jobs.finish(first, {"status":"failed","detail":"stale worker"})
        assert restarted.get("/api/hearth/research/jobs").json()[0]["status"] == "running"
        jobs.finish(second, {"status":"complete","result":{"market":"US","profiles":[]}})
        result = restarted.get("/api/hearth/research/jobs").json()[0]
        assert result["status"] == "complete" and result["id"] == id_


def test_simulation_recovers_a_report_written_before_worker_exit(client, monkeypatch):
    opened = client.post("/api/hearth/research/jobs", json={"market":"US","prices":[50,70],"approved":True})
    id_ = opened.json()["id"]
    jobs.claim_job(id_)
    folder = database_path().parent / "simulations" / id_ / "1"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps({"market":"US","status":"complete","profiles":[]}), encoding="utf-8")
    reclaimed = jobs.claim_job(id_, now=time.time()+jobs.LEASE_SECONDS+1)
    monkeypatch.setattr(jobs.subprocess, "run", lambda *args, **kwargs: pytest.fail("Completed report was rerun"))
    recovered = jobs.simulate(reclaimed)
    jobs.finish(reclaimed, recovered)
    assert client.get("/api/hearth/research/jobs").json()[0]["status"] == "complete"


def test_lost_channel_receipt_reconciles_without_a_second_send(client, monkeypatch):
    monkeypatch.setenv("TRANSEA_MESSAGE_STATUS_URL", "https://channel.example.test/status")
    with db(write=True) as conn:
        save(conn, "lead-1", "sweep", "lead", {"id":"lead-1","market":"US",
             "chat":"https://ig.me/m/trial_buyer"}, time.time())
    buyer = contact(client, lead="lead-1", text="Could you send specifications?")
    counts = {"send":0,"lookup":0}
    def dispatch(spec):
        counts["send"] += 1
        raise HTTPException(502, "response lost after send")
    def status(key):
        assert key == id_
        counts["lookup"] += 1
        return {"status":"sent","receipt":"channel-audited-id"}
    monkeypatch.setattr(connectors, "dispatch", dispatch)
    monkeypatch.setattr(connectors, "message_status", status)
    approval = "/api/sweep/approvals"
    id_ = client.post(approval,json={"kind":"followup","target":buyer["id"]}).json()["id"]
    url = approval + "/" + id_
    assert client.post(url,json={"decision":"approve"}).json()["status"] == "processing"
    assert jobs.run_one(id_)
    assert client.get(url).json()["delivery_state"] == "reconciling"
    with db(write=True) as conn:
        conn.execute("UPDATE jobs SET available=0 WHERE id=?", (id_,))
    with TestClient(app) as restarted:
        assert jobs.run_one(id_)
        assert restarted.get(url).json()["receipt"] == "channel-audited-id"
        assert restarted.post(url,json={"decision":"approve"}).json()["status"] == "sent"
        assert restarted.get("/api/sweep/feedback").json()["lead_funnel"]["contacted_leads"] == 1
    assert counts == {"send":1,"lookup":1}


def test_confirmed_missing_message_can_be_replayed_once_with_the_same_key(client, monkeypatch):
    monkeypatch.setenv("TRANSEA_MESSAGE_STATUS_URL", "https://channel.example.test/status")
    monkeypatch.setenv("TRANSEA_MESSAGE_REPLAY_ON_NOT_FOUND", "1")
    with db(write=True) as conn:
        save(conn, "lead-x", "sweep", "lead", {"id":"lead-x","market":"US",
             "chat":"https://ig.me/m/trial_buyer"}, time.time())
    sends = []

    def dispatch(spec):
        sends.append(spec["id"])
        raise HTTPException(502, "response lost before send could be confirmed")

    monkeypatch.setattr(connectors, "dispatch", dispatch)
    monkeypatch.setattr(connectors, "message_status", lambda _: {"status":"not_received"})
    approval = "/api/sweep/approvals"
    id_ = client.post(approval,json={"kind":"greet","target":"lead-x"}).json()["id"]
    url = approval+"/"+id_
    client.post(url,json={"decision":"approve"}).raise_for_status()
    assert jobs.run_one(id_)
    with db(write=True) as conn:
        conn.execute("UPDATE jobs SET available=0 WHERE id=?", (id_,))
    assert jobs.run_one(id_)
    assert jobs.run_one(id_)
    with db(write=True) as conn:
        conn.execute("UPDATE jobs SET available=0 WHERE id=?", (id_,))
    assert jobs.run_one(id_)
    assert client.get(url).json()["status"] == "failed"
    assert not jobs.run_one(id_) and sends == [id_, id_]


def test_work_clock_excludes_external_wait_and_freezes_trimmed_history(client, monkeypatch):
    def at(value):
        return datetime.fromisoformat(value+"+00:00").timestamp()
    friday = at("2026-12-18T16:00:00")
    monday = at("2026-12-21T10:00:00")
    tuesday = at("2026-12-22T10:00:00")
    with db(write=True) as conn:
        for i, hours in enumerate([1,2,2,2,100]):
            historical = workflow.create_in_transaction(conn, "hearth", "History", {}, 1.5, 24,
                                                        friday-5*86400, clock="business")
            conn.execute("""UPDATE nodes SET finished=?, service_seconds=?, next_check=NULL
                             WHERE project=? AND stage='discovery'""",
                         (friday-3*86400+i, hours*3600, historical["id"]))
        active = workflow.create_in_transaction(conn, "hearth", "Time test", {}, 1.5, 24, friday, clock="business")
        current = next(workflow.durations(conn, "hearth", monday, project=active["id"]))
        node = current["id"]
        assert current["expected_hours"] == 2 and current["baseline_method"] == "trimmed_mean"
        assert current["elapsed_hours"] == 2 and current["due_at"] == at("2026-12-21T11:00:00")
    monkeypatch.setattr(workflow, "time", SimpleNamespace(time=lambda:monday))
    assert client.put(f"/api/hearth/workflow/nodes/{node}/wait",json={"waiting":True,"reason":"等待客户样品"}).json()["state"] == "waiting"
    assert workflow.scan(at("2026-12-21T16:00:00")) == 0
    monkeypatch.setattr(workflow, "time", SimpleNamespace(time=lambda:tuesday))
    resumed = client.put(f"/api/hearth/workflow/nodes/{node}/wait",json={"waiting":False}).json()
    assert resumed["excluded_wait_hours"] == 8
    assert resumed["external_wait_hours"] == 24
    assert resumed["elapsed_hours"] == 2 and resumed["expected_hours"] == 2
    assert workflow.scan(at("2026-12-22T11:00:00")) == 0
    assert workflow.scan(at("2026-12-22T11:01:00")) == 1


def test_sales_feedback_uses_real_quote_exposures_and_reranks_leads(client, monkeypatch):
    monkeypatch.setattr(connectors,"discover",lambda *args:[
        {"source":"https://www.linkedin.com/in/a","score":6,"name":"A"},
        {"source":"https://www.linkedin.com/in/b","score":4,"name":"B"},
    ])
    leads = client.post("/api/sweep/actions/search", json={"market":"US","approved":True}).json()
    assert [item["name"] for item in leads] == ["A","B"]
    buyer = contact(client, lead=leads[1]["id"])
    now = datetime.now(timezone.utc)
    with db(write=True) as conn:
        save(conn,"experiment","sweep","simulation",{"id":"experiment","status":"complete","market":"US",
            "result":{"source":"synthetic_llm","market":"US","sku":"SW-PRO-DEMO",
                      "offers":[{"id":"offer_1","price":500,"currency":"USD","buy":3}]}},time.time())
    url = "/api/sweep/feedback"
    exposure = {"event_id":"quote-1","kind":"price_presented","market":"US","contact":buyer["id"],
                "occurred_at":(now-timedelta(hours=2)).isoformat(),"experiment":"experiment","offer":"offer_1",
                "evidence":"Email quote Q-500","actor":"Taylor"}
    inquiry = exposure | {"event_id":"reply-1","kind":"qualified_inquiry","evidence":"Email asking for shipment lead time",
                          "occurred_at":(now-timedelta(hours=1)).isoformat()}
    assert client.post(url,json=inquiry).status_code == 422
    assert client.post(url,json=exposure).status_code == 201
    assert client.post(url,json=inquiry).status_code == 201
    assert client.post(url,json=inquiry).status_code == 201
    assert client.post(url,json=inquiry | {"evidence":"Different message"}).status_code == 409
    outcomes = client.get(url+"?market=US&experiment_id=experiment").json()
    offer = outcomes["price_offers"][0]
    assert offer["quoted_contacts"] == offer["qualified_inquiry"] == 1
    assert offer["qualified_inquiry_rate"] == 1.0 and offer["converted"] == 0
    assert outcomes["event_counts"]["qualified_inquiry"] == 1
    audit = client.get("/api/sweep/feedback/events?market=US").json()
    assert [(row["event_id"], row["evidence"]) for row in audit] == [
        ("reply-1",inquiry["evidence"]),("quote-1",exposure["evidence"])]
    ranking = client.get("/api/sweep/actions?market=US").json()["leads"]
    assert [(lead["name"],lead["match_score"],lead["feedback_score"]) for lead in ranking] == [("B",4,3),("A",6,0)]


def test_legacy_order_links_to_the_original_project_without_duplicates(client):
    with db(write=True) as conn:
        project = workflow.create_in_transaction(conn,"hearth","Legacy order",{},1.5,24,time.time())
        save(conn,"old-approval","hearth","approval",{"id":"old-approval","status":"created","kind":"order",
            "order":{"market":"US","sku":"AF-50-DEMO","quantity":20,"sentence":"向美国出货 20 台"},
            "project":project},time.time())
    initialize()
    orders.migrate_legacy()
    orders.migrate_legacy()
    records = client.get("/api/hearth/orders").json()
    assert len(records) == 1 and records[0]["project_id"] == project["id"]
    assert client.get("/api/hearth/workflow").json()["projects"][0]["order_id"] == records[0]["id"]
