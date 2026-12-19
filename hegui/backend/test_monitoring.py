"""Contract checks for multilingual intake and project isolation. No live API calls."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from .main import app
from . import batches, eping, feeds, risk_center, strategy, verification
from .model_log import timestamp
from .store import db


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(
            os.environ,
            TRANSEA_DB=str(Path(temp.name) / "project.db"),
            DEEPSEEK_API_KEY="unit",
            WTO_API_KEY="unit",
            TRANSEA_AUTO_COLLECT="0",
        )
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app)
        self.addCleanup(self.api.close)
        self.facts = dict(project_name="厨房新品", destination="DE", product_category="空气炸锅")
        self.output = dict(
            category="空气炸锅",
            sector="appliance",
            english_name="air fryer",
            keywords=["air fryer", "electric cooking appliance"],
            local_terms=["Heißluftfritteuse"],
            risk_terms=["fire", "Brand", "recall"],
            questions=[dict(field="power", question="功率是多少", why="确定测试条件")],
        )

        def responder(url, **kwargs):
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json=dict(choices=[dict(message=dict(content=json.dumps(self.output)))]),
            )

        for p in [
            patch("backend.model_log.httpx.post", side_effect=responder),
            patch(
                "backend.regulations.discover",
                return_value=dict(queries=[], verified=0, error="test"),
            ),
        ]:
            p.start()
            self.addCleanup(p.stop)

    def create(self, **other):
        r = self.api.post("/assessments", json=self.facts | other)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_preview_answers_and_market_change(self):
        preview = self.api.post("/assessments/preview", json=self.facts).json()
        self.assertEqual(preview["information"]["missing_fields"], ["power"])
        first = self.create()
        self.assertEqual(first["information"]["status"], "信息不全")
        self.assertEqual(
            first["classification"]["search_terms"],
            ["air fryer", "electric cooking appliance", "Heißluftfritteuse"],
        )
        base = "/assessments/" + first["id"]
        self.assertEqual(self.api.get(base + "/model-calls").json()["succeeded"], 1)
        self.assertEqual(
            self.api.get(base + "/risk-center").json()["selected_sources"][0], "APPLiA"
        )
        self.assertEqual(self.api.get(base + "/monitoring").json()["members"], ["U918", "C276"])
        second = self.api.post(base + "/answers", json={"power": 1200, "destination": "US"}).json()
        self.assertEqual(second["information"]["missing_fields"], [])
        self.assertFalse(self.api.get(base + "/monitoring").json()["enabled"])
        self.assertTrue(second["monitoring"]["enabled"])
        self.assertEqual(second["monitoring"]["members"], ["C840"])
        self.assertEqual(feeds.sources(second["monitoring"]), ["CPSC"])
        self.assertEqual(self.api.get(base).json()["product"]["destination"], "DE")
        self.assertEqual(len(self.api.get("/assessments").json()), 2)
        self.assertEqual(
            self.api.post("/assessments", json=self.facts | dict(destination="ZZ")).status_code, 422
        )

    def test_confirmation_and_scope(self):
        for other, hs in [
            ({}, None),
            ({"hs_code": "851679"}, None),
            ({"hs_code": "851679", "hs_confirmed": True}, "851679"),
            ({"hs_code": "000000", "hs_confirmed": True}, None),
        ]:
            a = self.create(**other)
            with patch("backend.eping.fetch", return_value={}) as fetch:
                result = eping.check(a["id"], a["monitoring"])
                self.assertEqual(result["status"], "ok")
                self.assertEqual(fetch.call_args.args[3], ["U918", "C276"])
                terms = fetch.call_args.args[4]
                self.assertIn(("freeText", "air fryer"), terms)
                self.assertIn(("freeText", "electric cooking appliance"), terms)
                self.assertEqual([t for k, t in terms if k == "hs"], [hs] if hs else [])
        self.assertEqual(
            self.api.post("/assessments", json=self.facts | dict(hs_confirmed=True)).status_code,
            422,
        )

    def test_scoped_rss_dedup_and_failures(self):
        a = self.create()
        b = self.create()

        def check(aid):
            return self.api.get("/assessments/" + aid + "/watch").json()

        article = dict(
            title="Air fryer product recall",
            url="https://example.com/item?utm_source=test",
            published_at=timestamp(),
            summary="air fryer fire",
        )
        with patch("backend.feeds.fetch_feed", return_value=[article]), patch(
            "backend.feeds.search_rss", return_value=("search_rss", [article])
        ):
            for name in ["BEUC", "Rückrufe"]:
                feeds.collect_feed(a["id"], a["monitoring"], name)
        with patch("backend.feeds.fetch_feed", side_effect=httpx.ReadTimeout("test")):
            feeds.collect_feed(a["id"], a["monitoring"], "BEUC")
        items = check(a["id"])["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["evidence_status"], "待核实舆情")
        self.assertEqual(len(items[0]["mentions"]), 1)
        self.assertEqual(check(a["id"])["sources"]["BEUC"]["status"], "error")
        self.assertFalse(check(b["id"])["items"])
        self.assertEqual(
            len(self.api.get("/assessments/" + a["id"] + "/monitoring/history").json()), 3
        )
        self.assertEqual(
            len(
                feeds.deduplicate(
                    [
                        dict(article, original_url=article["url"], published=timestamp()),
                        dict(
                            article, original_url="https://example.com/item", published=timestamp()
                        ),
                    ]
                )
            ),
            1,
        )

    def test_unverified_event_cannot_change_budget(self):
        a = self.create()
        record = dict(
            title="Air fryer",
            original_url="https://example.com/x",
            source="BEUC",
            published=timestamp(),
            unverified=True,
        )
        batches.collect(a["id"], "BEUC", {}, lambda: ({}, [record]))
        self.output = dict(
            items=[
                dict(
                    source_id="1",
                    title="召回",
                    relevant=True,
                    level="高",
                    reason="同类产品",
                    impact="待查",
                    advice="核实",
                    next_check="主管部门",
                    task_ids=[],
                    adjustments=[
                        dict(
                            task_id="invented",
                            priority="P0",
                            action="测试",
                            extra_days=10,
                            extra_cny=[100, 110],
                            basis="估算",
                        )
                    ],
                )
            ]
        )
        with patch("backend.verification.verify", return_value={"status": "待核查"}) as lookup:
            result = risk_center.generate(a["id"])
            self.assertIsNone(result["report"]["items"][0]["draft"])
            self.assertEqual(lookup.call_count, 1)
            self.assertTrue(risk_center.generate(a["id"])["cached"])
            self.assertFalse(risk_center.current(a["id"])["pending"])
            metrics = risk_center.metrics(a["id"])
            self.assertEqual(metrics["sources"]["BEUC"]["new_relevant"], 1)
            self.assertEqual(metrics["sources"]["BEUC"]["traceable"], 1)
        self.assertFalse(verification.official("https://www.cpsc.gov.example.org/x", ["cpsc.gov"]))
        self.assertTrue(verification.official("https://www.cpsc.gov/x", ["cpsc.gov"]))

    def test_missing_credentials_and_uncovered_market(self):
        with patch.dict(os.environ, DEEPSEEK_API_KEY=""):
            a = self.create(destination="BR")
            self.assertEqual(a["information"]["status"], "待检查")
            self.assertEqual(risk_center.current(a["id"])["selected_sources"], [])
            result = self.api.post("/assessments/" + a["id"] + "/monitoring/refresh").json()
            self.assertEqual(result["analysis"], "skipped")

    def test_unsupported_suggestions_are_dropped(self):
        self.output.update(
            sector="food",
            questions=[
                dict(field=f, question="补充", why="测试")
                for f in ("voltage", "material_composition", "unknown")
            ],
        )
        p = self.create(product_category="水果糖", electric=False)
        self.assertEqual(p["information"]["missing_fields"], ["material_composition"])
        self.assertIn("EFSA", feeds.sources(p["monitoring"]))
        self.assertNotIn("APPLiA", feeds.sources(p["monitoring"]))
