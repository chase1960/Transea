"""Regression coverage for cross-module workflows and explicit side effects."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import shutil
import time

from fastapi.testclient import TestClient
import pytest

from transea import connectors, workflow
from transea.app import app
from transea.store import db


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSEA_PLATFORM_DB", str(tmp_path / "platform.sqlite3"))
    monkeypatch.setenv("TRANSEA_DB", str(tmp_path / "hegui.sqlite3"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("TRANSEA_MESSAGE_WEBHOOK", raising=False)
    with TestClient(app) as session:
        yield session


def test_market_archive_and_product_scoped_compliance(client):
    archive = client.get("/api/hearth/research/archive").json()
    assert len(archive["profiles"]) == 3
    assert archive["metadata"]["market"] == "US"
    assert archive["offers"] == []
    assert client.get("/api/sweep/research/archive").json()["profiles"] == []
    risk = client.get("/api/hearth/compliance?market=DE").json()
    assert {item["level"] for item in risk["risks"]} == {"high", "medium", "low"}
    assert client.post("/api/hearth/compliance", json={"market":"DE","approved":False}).status_code == 422
    check = client.post("/api/hearth/compliance", json={"market":"DE","approved":True})
    assert check.status_code == 200, check.text
    history = client.get("/api/hearth/compliance/history").json()
    assert len(history) == 1
    url = "/api/hearth/compliance/" + history[0]["id"] + "/monitoring"
    assert client.get(url).status_code == 200
    assert client.get(url.replace("/hearth/", "/sweep/")).status_code == 404


def test_order_confirmation_is_atomic_and_idempotent(client):
    base = "/api/hearth/approvals"
    draft = client.post(base, json={"kind":"order","sentence":"向美国出货 500 台"}).json()
    assert draft["order"]["quantity"] == 500
    assert client.get("/api/hearth/workflow").json()["projects"] == []
    url = base + "/" + draft["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(url, json={"decision":"approve"}).json(), range(2)))
    assert all(row["status"] == "created" for row in results)
    assert results[0]["project"] == results[1]["project"]
    flow = client.get("/api/hearth/workflow").json()
    assert len(flow["projects"]) == 1
    assert [n["state"] for n in flow["nodes"]] == ["active", "pending", "pending", "pending", "pending"]
    assert client.post("/api/hearth/approvals", json={"kind":"order","sentence":"向美国出货 -5 台"}).status_code == 422


def test_stage_baseline_reminders_cooldown_and_ordering(client):
    point = time.time()
    for i, hours in enumerate([2, 3, 4]):
        project = workflow.create("hearth", f"History {i}", {}, 1.5, 24)
        with db(write=True) as conn:
            conn.execute("UPDATE nodes SET started=?,finished=? WHERE project=? AND ordinal=0",
                         (point - (30 + hours) * 3600, point - 30 * 3600, project["id"]))
    project = workflow.create("hearth", "Current order", {"discovery":"Riley"}, 1.5, 24)
    with db(write=True) as conn:
        conn.execute("UPDATE nodes SET started=? WHERE project=? AND ordinal=0",
                     (point - 5 * 3600, project["id"]))
    flow = client.get("/api/hearth/workflow").json()
    first, second, *_ = [n for n in flow["nodes"] if n["project"] == project["id"]]
    assert (first["state"], first["expected_hours"], first["samples"]) == ("blocked", 3, 3)
    assert client.post(f"/api/hearth/workflow/nodes/{second['id']}/complete").status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(lambda _: workflow.scan(now=point), range(2))) == 1
    assert workflow.scan(now=point+3600) == 0
    inbox = client.get("/api/hearth/notifications?owner=Riley").json()
    assert len(inbox) == 1
    assert client.put("/api/hearth/notifications/" + inbox[0]["id"] + "/read").json()["read"]
    completed = f"/api/hearth/workflow/nodes/{first['id']}/complete"
    assert client.post(completed).status_code == client.post(completed).status_code == 200
    assert workflow.scan(now=point+25*3600) == 0


def test_customer_handoff_and_authorized_message(client, monkeypatch):
    base = "/api/sweep"
    sent = []
    monkeypatch.setattr(connectors, "dispatch", lambda action: sent.append(action) or
                        {"status":"sent","receipt":"test-only"})
    contact = {"name":"Facilities buyer","sales_owner":"Riley",
               "last_contact":(datetime.now(timezone.utc)-timedelta(days=9)).isoformat(),
               "profile_url":"https://www.instagram.com/facilities_user/",
               "messages":[{"role":"sales","text":"I want to buy 200 units."},
                           {"role":"customer","text":"Send specifications. Budget USD 900."}]}
    saved = client.post(base+"/contacts",json=contact).json()
    assert saved["requirements"]["intent"] == "interest"
    assert "quantity" not in saved["requirements"]["fields"]
    assert client.get(base+"/contacts").json()[0]["segment"] == "light"
    draft = client.post(base+"/approvals",json={"kind":"followup","target": saved["id"]}).json()
    assert sent == []
    url = base+"/approvals/"+draft["id"]
    assert client.post(url,json={"decision":"approve"}).json()["status"] == "sent"
    assert client.post(url,json={"decision":"approve"}).json()["receipt"] == "test-only"
    assert len(sent) == 1
    assert client.get(base+"/contacts").json()[0]["segment"] == "recent"
    contact["messages"].append({"role":"customer","text":"I am ready to order 300 units."})
    edited = client.put(base+"/contacts/"+saved["id"],json=contact).json()
    assert edited["requirements"]["fields"]["quantity"]["value"] == "300"
    assert client.get(base+"/contacts").json()[0]["handoff"] == "Riley"


@pytest.mark.parametrize("kind, signature", [("image", b"\x89PNG"), ("video", b"ftyp")])
def test_media_after_confirmation(client, kind, signature):
    if kind == "video" and not shutil.which("ffmpeg"):
        pytest.importorskip("imageio_ffmpeg")
    base = "/api/hearth/approvals"
    draft = client.post(base, json={"kind":kind,"scene":"family"}).json()
    url = base + "/" + draft["id"]
    assert client.get(url+"/media").status_code == 404
    action = client.post(url,json={"decision":"approve"}).json()
    assert action["status"] == "generated", action
    assert signature in client.get(url+"/media").content[:20]
