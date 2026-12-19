import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from engineering.domain import Scenario, evaluate
from engineering.server import app


def test_large_profit_cannot_override_electrical_mismatch():
    result = evaluate(Scenario(market="DE", price=999))
    assert result["economics"]["contribution_usd"] > 0
    assert next(r for r in result["risks"] if r["id"] == "electrical")["status"] == "blocked"
    assert result["readiness"].startswith("暂缓试销")


def test_matching_voltage_does_not_clear_missing_safety_evidence():
    result = evaluate(Scenario(market="DE", voltage=230, frequency_hz=50, plug="EU"))
    assert next(r for r in result["risks"] if r["id"] == "electrical")["status"] == "review"
    assert next(r for r in result["risks"] if r["id"] == "safety")["status"] == "missing"


def test_negative_contribution_has_no_break_even():
    result = evaluate(Scenario(price=1))
    assert result["economics"]["contribution_usd"] < 0
    assert result["economics"]["break_even_units"] is None
    assert any(r["id"] == "margin" and r["status"] == "blocked" for r in result["risks"])


def test_currency_and_capacity_change_propagate():
    base = evaluate(Scenario(market="DE", price=70))
    larger = evaluate(Scenario(market="DE", price=70, capacity_l=6))
    assert base["economics"]["gross_revenue_usd"] == pytest.approx(75.6)
    assert larger["economics"]["contribution_usd"] < base["economics"]["contribution_usd"]
    assert larger["economics"]["lead_days"] == base["economics"]["lead_days"] + 7
    assert larger["economics"]["break_even_units"] > base["economics"]["break_even_units"]


def test_moq_is_a_separate_gate():
    result = evaluate(Scenario(quantity=100))
    assert any(r["id"] == "moq" and r["status"] == "blocked" for r in result["risks"])


@pytest.mark.parametrize("payload", [{"quantity": 0}, {"market": "CN"}, {"price": -5}, {"capacity_l": 99}, {"price": float("nan")}])
def test_invalid_scenario_is_rejected(payload):
    with pytest.raises(ValidationError):
        Scenario(**payload)


def test_api_and_report_keep_human_and_simulation_separate():
    with TestClient(app) as client:
        workspace = client.get("/api/workspace").json()
        assert len(workspace["fixture"]["markets"]) == 3
        result = client.post("/api/evaluate", json={"market": "GB", "capacity_l": 6}).json()
        assert result["human_validation"]["count"] == 0
        report = client.post("/api/report", json={"price": 1})
        assert report.status_code == 200
        assert "真人反馈：0" in report.text
        assert "不可计算（毛利非正）" in report.text
        assert client.post("/api/evaluate", json={"quantity": -1}).status_code == 422
        assert client.post("/api/jobs/anything").status_code == 404
        assert client.get("/api/survey").json()["status"] == "draft_not_published"


def test_non_text_document_is_rejected():
    with TestClient(app) as client:
        assert client.post("/api/documents", content=b"\xff\xfe").status_code == 400
