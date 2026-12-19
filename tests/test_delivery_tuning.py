"""Regressions for replay safety, job delivery, and decision evidence."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from transea import jobs, research
from transea.app import app
from transea.store import db, save


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSEA_PLATFORM_DB", str(tmp_path / "platform.sqlite3"))
    monkeypatch.setenv("TRANSEA_DB", str(tmp_path / "hegui.sqlite3"))
    monkeypatch.setenv("TRANSEA_EMBEDDED_WORKERS", "0")
    monkeypatch.delenv("TRANSEA_HEGUI_AUTO_COLLECT", raising=False)
    monkeypatch.delenv("TRANSEA_MESSAGE_WEBHOOK", raising=False)
    with TestClient(app) as browser:
        yield browser


def test_same_order_preview_key_recovers_confirmation_after_response_loss(client):
    url = "/api/hearth/approvals"
    headers = {"Idempotency-Key": "one-user-order"}
    spec = {"kind":"order", "sentence":"向美国出货 500 台"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        drafts = list(pool.map(lambda _: client.post(url, json=spec, headers=headers).json(), range(2)))
    assert drafts[0]["id"] == drafts[1]["id"]
    key = drafts[0]["id"]
    confirmed = client.post(url+"/"+key,json={"decision":"approve"}).json()
    recovered = client.post(url,json=spec,headers=headers).json()
    assert recovered["status"] == "created" and recovered["order_id"] == confirmed["order_id"]
    assert client.post(url,json=spec | {"sentence":"向美国出货 501 台"},headers=headers).status_code == 409
    assert len(client.get("/api/hearth/orders").json()) == 1


def test_media_approval_returns_before_work_and_can_be_recovered(client):
    base = "/api/hearth/approvals"
    id_ = client.post(base, json={"kind":"image","scene":"solo"}).json()["id"]
    action = base + "/" + id_
    headers = {"Prefer": "respond-async"}
    accepted = client.post(action, json={"decision":"approve"}, headers=headers)
    assert accepted.status_code == 202 and accepted.json()["status"] == "processing"
    assert client.get(action+"/media").status_code == 404
    first = jobs.claim_job(id_)
    output = jobs.render_media(first)
    assert output["status"] == "generated"
    # Worker stopped after persisting the image but before recording completion.
    second = jobs.claim_job(id_, now=time.time()+jobs.MEDIA_LEASE+1)
    recovered = jobs.render_media(second)
    assert recovered["artifact"] == output["artifact"]
    jobs.finish(second, recovered)
    assert client.get(action+"/media").content.startswith(b"\x89PNG")
    assert client.get(base).json()[0]["status"] == "generated"
    assert client.post(action,json={"decision":"approve"},headers=headers).json()["status"] == "generated"


def test_simulation_request_replay_small_poll_and_market_scope(client):
    url = "/api/hearth/research/jobs"
    payload = {"market":"GB","prices":[50,70],"approved":True}
    headers = {"Idempotency-Key":"price-run-1"}
    first = client.post(url, json=payload, headers=headers)
    assert first.status_code == 202
    id_ = first.json()["id"]
    assert client.post(url,json=payload,headers=headers).json()["id"] == id_
    assert client.post(url,json=payload | {"prices":[60,80]},headers=headers).status_code == 409
    job = jobs.claim_job(id_)
    jobs.finish(job, {"status":"complete","result":{"market":"GB","profiles":[],
                "pricing_responses":[{"public_speech":["word "*60000]}]}})
    full = client.get(url+"?market=GB")
    compact = client.get(url+"?market=GB&compact=true")
    status = client.get(url+"/"+id_+"/status")
    assert len(full.content) > 200000 and len(compact.content) < 1024 and len(status.content) < 512
    assert "result" not in status.json() and status.json()["status"] == "complete"
    assert client.get(url+"?market=DE&compact=true").json() == []
    assert client.get(url.replace("hearth", "sweep")+"/"+id_+"/status").status_code == 404


def test_readiness_reflects_configuration_and_backlog_without_external_calls(client, monkeypatch):
    monkeypatch.delenv("TRANSEA_SEARCH_KEY", raising=False)
    first = client.get("/api/hearth/readiness").json()
    assert first["mode"] == "configuration_only" and first["worker_mode"] == "external"
    assert not first["services"]["lead_search"]
    monkeypatch.setenv("TRANSEA_SEARCH_KEY","fixture-key-not-exposed")
    client.post("/api/hearth/research/jobs",json={"market":"US","prices":[50,70],"approved":True}).raise_for_status()
    response = client.get("/api/hearth/readiness")
    assert response.json()["services"]["lead_search"] and response.json()["queue"]["simulation"]["queued"] == 1
    assert "fixture-key-not-exposed" not in response.text


def test_pricing_never_counts_ambiguous_or_missing_simulated_votes():
    offers = [{"id":"offer_1","price":50},{"id":"offer_2","price":70}]
    first = research.price_votes(["offer_1: BUY", "offer_1: PASS", "offer_2: INQUIRE"], offers)
    assert first == {"offer_1":None,"offer_2":"inquire"}
    summary = research.offer_summary(offers,[{"responses":first}],"USD","US","sku",expected=3)
    assert {p["id"]:p["unknown"] for p in summary} == {"offer_1":3,"offer_2":2}
    assert research.validation_candidate(summary)["reason"] == "incomplete_evidence"
    assert research.supported_findings({"routine":{"value":"hidden","quote":"secret"}},["routine"],["public"]) == ({},{})


def test_card_creation_recovers_save_by_retry_key(client):
    body = {"name":"Retry Buyer","sales_owner":"Sales","last_contact":"2025-01-01T00:00:00Z",
            "messages":[{"role":"customer","text":"Send a product quote."}]}
    url = "/api/hearth/contacts"
    headers = {"Idempotency-Key":"buyer-save"}
    initial = client.post(url,json=body,headers=headers).json()
    repeated = client.post(url,json=body,headers=headers).json()
    assert initial["id"] == repeated["id"]
    assert len(client.get(url).json()) == 1
