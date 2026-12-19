"""Run from the repository root with python -m unittest backend.test_backend."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from .main import app


class DemoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(
            os.environ, {"TRANSEA_DB": str(Path(temp.name) / "demo.db"), "DEEPSEEK_API_KEY": ""}
        )
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app)
        self.addCleanup(self.api.close)
        self.product = self.api.get("/demo/product").json()

    def create(self, **overrides):
        response = self.api.post("/assessments", json=self.product | overrides)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def seed_strategy(self, aid):
        from . import strategy
        from .store import db

        with db(write=True) as conn:
            profile = strategy.get(conn, aid)
            profile.pop("enabled")
            profile.pop("error", None)
            profile.update(
                status="ready",
                keywords=["electric kettle", "household appliance"],
                sector="appliance",
            )
            strategy.save(conn, aid, profile)
        return profile

    def fixture_project(self):
        # Non-legal fixture for testing execution, monitoring and immutable versions.
        cards = [
            dict(rule_id=i, title=i, status="信息不足", missing_fields=[])
            for i in ("WEEE", "OP", "PACK")
        ]
        tasks = [
            dict(
                id=k,
                title=k,
                owner="测试",
                days=days,
                priority="P2",
                min_cny=low,
                max_cny=high,
                depends_on=deps,
                rule_ids=["PACK"],
            )
            for k, days, low, high, deps in [
                ("material", 3, 0, 0, []),
                ("design", 7, 5000, 5500, ["material"]),
                ("test", 21, 15000, 16500, ["design"]),
                ("file", 3, 0, 0, ["test"]),
                ("register", 14, 3000, 3300, []),
                ("translate", 5, 0, 0, []),
                ("pack", 7, 2000, 2200, ["translate"]),
            ]
        ]
        with patch(
            "backend.regulations.discover", return_value=dict(queries=[], verified=1)
        ), patch(
            "backend.main.generate",
            return_value=(cards, [], tasks, [dict(name="测试")], dict(mode="test")),
        ):
            project = self.create()
            self.seed_strategy(project["id"])
            return project

    def test_live_watch_deduplicates_and_never_changes_plan(self):
        from .store import db, encode
        from .watch import APPLIA, INDEX

        project = self.fixture_project()
        url = "/assessments/" + project["id"]
        initial_plan = self.api.get(url + "/versions").json()
        stamp = datetime.now(timezone.utc).isoformat()
        original = APPLIA + "/news/household-action"
        alias = APPLIA + "/news/second-post"
        sentence = "We propose checks for an EU economic operator and valid WEEE registration."
        pages = {
            INDEX: f'<main><a href="{alias}">Reprint</a><a href="{original}">Original</a></main>',
            alias: f'<link rel="canonical" href="{original}">',
            original: f'<meta property="article:published_time" content="{stamp}">'
            f'<article><h1>Household appliances</h1><div class="prose"><p>{sentence}</p></div></article>',
        }
        wine = dict(
            title="Permitted oenological practices",
            products="Wine products",
            description="Packaging requirements",
            distributed=stamp,
            official_url=None,
            document_symbol="test-wine",
        )
        from . import batches, watch as watcher

        profile = self.seed_strategy(project["id"])
        batches.collect(
            project["id"],
            "WTO ePing",
            {},
            lambda: (
                {},
                [
                    dict(
                        source="WTO ePing",
                        published=stamp,
                        document_symbol="test-kettle",
                        original_url=None,
                        details=wine | dict(products="Electric kettles"),
                    )
                ],
            ),
        )

        client_cls = httpx.Client

        def get_page(request):
            body = pages.get(str(request.url))
            return httpx.Response(200, text=body) if body else httpx.Response(503)

        def client(**kwargs):
            return client_cls(transport=httpx.MockTransport(get_page), **kwargs)

        with patch("backend.watch.httpx.Client", side_effect=client):
            refresh = "/monitor/watch/refresh"
            self.assertEqual(self.api.post(refresh).json()["new_or_revised"], 1)
            self.assertEqual(self.api.post(refresh).json()["new_or_revised"], 0)
            watcher.applia(project["id"], profile)
            watch = self.api.get(url + "/watch").json()
            self.assertEqual(len(watch["items"]), 2)
            article = next(i for i in watch["items"] if i["source"] == "APPLiA")
            self.assertEqual(
                (article["independent_sources"], article["mention_urls"], article["revision"]),
                (1, 2, 1),
            )
            self.assertEqual(article["evidence"], {"WEEE": sentence, "OP": sentence})
            self.assertEqual(
                [i.get("document_symbol") for i in watch["items"] if i["source"] == "WTO ePing"],
                ["test-kettle"],
            )
            pages[original] = pages[original].replace(sentence, sentence + " Updated conditions.")
            pages[original] = pages[original].replace("valid WEEE", "current WEEE")
            self.assertEqual(self.api.post(refresh).json()["new_or_revised"], 1)
            watcher.applia(project["id"], profile)
            saved = self.api.get(url + "/watch").json()
            del pages[original]
            self.assertEqual(self.api.post(refresh).status_code, 502)
            watcher.applia(project["id"], profile)
            failed = self.api.get(url + "/watch").json()
            self.assertEqual(saved["items"], failed["items"])
            self.assertEqual(
                saved["sources"]["APPLiA"]["last_success"],
                failed["sources"]["APPLiA"]["last_success"],
            )
            self.assertTrue(failed["sources"]["APPLiA"]["error"])
        self.assertEqual(self.api.get(url + "/versions").json(), initial_plan)
        foreign = self.create(destination="US")
        self.assertEqual(
            self.api.get("/assessments/" + foreign["id"] + "/watch").json()["items"], []
        )

    def test_risk_analysis_and_audit(self):
        from .store import db, encode

        project = self.fixture_project()
        base = "/assessments/" + project["id"]
        endpoint = base + "/risk-center"
        logs = base + "/model-calls"
        stamp = datetime.now(timezone.utc).isoformat()
        wine = dict(
            title="Wine",
            products="Wine products",
            description="Packaging",
            distributed=stamp,
            document_symbol="wine",
        )
        article = dict(
            title="Household appliances",
            published=stamp,
            household_scope=True,
            evidence={"WEEE": "Check WEEE registration."},
        )
        from . import batches

        def publish_wine(title):
            batches.collect(
                project["id"],
                "WTO ePing",
                {},
                lambda: (
                    {},
                    [
                        dict(
                            source="WTO ePing",
                            published=stamp,
                            document_symbol="wine",
                            original_url=None,
                            title=title,
                            details=wine,
                        )
                    ],
                ),
            )

        publish_wine("Wine")
        batches.collect(
            project["id"],
            "APPLiA",
            {},
            lambda: (
                {},
                [
                    dict(
                        source="APPLiA",
                        original_url="https://www.applia-europe.eu/news/test",
                        **article,
                    )
                ],
            ),
        )
        self.assertEqual(self.api.post(endpoint).status_code, 503)
        self.assertEqual(self.api.get(logs).json()["attempted"], 0)
        decision = dict(
            title="行业倡议",
            level="中",
            reason="关注注册",
            impact="可能影响上架",
            advice="核查注册",
            next_check="主管机关公告",
        )
        rows = [
            dict(**decision, source_id="S1", relevant=False, task_ids=[]),
            dict(
                **decision,
                source_id="S2",
                relevant=True,
                task_ids=["register"],
                adjustments=[
                    dict(
                        task_id="register",
                        priority="P0",
                        action="核实凭证",
                        extra_days=2,
                        extra_cny=[100, 110],
                        basis="核查成本估算",
                    )
                ],
            ),
        ]

        def provider(url, **kwargs):
            self.assertIn("10%", kwargs["json"]["messages"][0]["content"])
            data = json.loads(kwargs["json"]["messages"][1]["content"])
            self.assertEqual(data["candidates"][0]["details"]["products"], "Wine products")
            self.assertEqual(data["candidates"][1]["evidence"], article["evidence"])
            self.assertEqual(data["tasks"], project["plan"]["tasks"])
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "usage": {"total_tokens": 31},
                    "choices": [{"message": {"content": encode({"items": rows})}}],
                },
            )

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-secret"}), patch(
            "backend.model_log.httpx.post", side_effect=provider
        ) as send:
            first = self.api.post(endpoint)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertFalse(first.json()["cached"])
            self.assertTrue(self.api.post(endpoint).json()["cached"])
            send.assert_called_once()
            report = self.api.get(endpoint).json()["report"]
            self.assertFalse(report["items"][0]["relevant"])
            draft = report["items"][1]["draft"]
            self.assertEqual(draft["proposed_cny"], [25100, 27610])
            self.assertEqual(draft["proposed_days"], 34)
            self.assertEqual(self.api.get(base).json()["plan"], project["plan"])
            call_id = report["items"][1]["call_id"]
            detail = self.api.get(f"{logs}/{call_id}")
            self.assertNotIn("test-secret", detail.text)
            self.assertEqual(detail.json()["usage"]["total_tokens"], 31)
            self.assertEqual(json.loads(detail.json()["response"])["items"], rows)
            publish_wine("Updated")
            rows[1]["task_ids"] = ["invented"]
            self.assertEqual(self.api.post(endpoint).status_code, 502)
            saved = self.api.get(endpoint).json()
            self.assertTrue(saved["stale"])
            stale = dict(
                report_id=saved["report_id"],
                source_id="S2",
                expected_version=1,
                action="adopt",
                reason="核查",
            )
            self.assertEqual(self.api.post(endpoint + "/decisions", json=stale).status_code, 409)
            self.assertEqual(saved["report"], report)
            audit = self.api.get(logs).json()
            self.assertEqual((audit["attempted"], audit["succeeded"]), (2, 1))
            self.assertEqual(audit["items"][0]["status"], "failed")
            self.assertEqual(self.api.get(base).json()["version"], 1)

    def test_draft_versions_and_retries(self):
        from .risk_center import Decision, inputs, scenario
        from .store import db, encode

        project = self.fixture_project()
        aid = project["id"]
        base = f"/assessments/{aid}"
        decision_url = base + "/risk-center/decisions"
        with db(write=True) as conn:
            _, context, fingerprint = inputs(conn, aid)
            items = []
            for source in ["S1", "S2", "S3"]:
                d = Decision(
                    source_id=source,
                    relevant=True,
                    level="中",
                    title="补充检测",
                    reason="新通报",
                    advice="核查",
                    impact="排期",
                    next_check="报价",
                    task_ids=["material"],
                    adjustments=[
                        dict(
                            task_id="material",
                            priority="P0",
                            action="预约复核",
                            proposed_owner="测试主管",
                            extra_days=2,
                            extra_cny=[100, 110],
                            basis="报价",
                        )
                    ],
                )
                items.append(
                    dict(
                        source_id=source,
                        relevant=True,
                        title=d.title,
                        reason="新风险",
                        evidence=dict(source="WTO ePing", document_symbol=source),
                        draft=scenario(d, context),
                    )
                )
            report_id = conn.execute(
                "INSERT INTO risk_reports(assessment,fingerprint,created,payload) VALUES(?,?,?,?)",
                (aid, fingerprint, project["created"], encode(dict(plan_version=1, items=items))),
            ).lastrowid
        body = dict(
            expected_version=1, report_id=report_id, source_id="S1", reason="已核实", action="adopt"
        )

        def submit(**changes):
            return self.api.post(decision_url, json=body | changes)

        pending = self.api.get(base + "/risk-center").json()["pending"]
        self.assertEqual(len(pending), 3)
        self.assertEqual(pending[0]["choices"], ["switch", "keep"])
        self.assertEqual(pending[0]["draft"]["comparison"][0]["after"]["owner"], "测试主管")
        self.assertEqual(submit(reason=" ").status_code, 422)
        self.assertEqual(submit(action="defer").json()["result_version"], 1)
        self.assertEqual(submit(action="keep", source_id="S2").json()["result_version"], 1)
        self.assertEqual(submit(source_id="S2").status_code, 409)
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: submit(action="switch").json(), range(2)))
        self.assertEqual(responses[0], responses[1])
        self.assertEqual(responses[0]["result_version"], 2)
        self.assertEqual(submit(source_id="S3").status_code, 409)
        self.assertEqual(submit(source_id="S3", expected_version=2).status_code, 409)
        self.assertTrue(self.api.get(base + "/risk-center").json()["stale"])
        plan = self.api.get(base).json()["plan"]
        self.assertEqual(plan["cost"]["one_time"], [25100, 27610])
        self.assertEqual(plan["duration_days"], 36)
        self.assertEqual(plan["paths"][0]["duration_days"], 36)
        self.assertEqual(self.api.post(base + "/events", json={"event": "B"}).json()["version"], 2)
        self.assertEqual(self.api.get(base + "/versions/1").json()["plan"], project["plan"])
        for _ in range(2):
            result = self.api.post(
                base + "/versions/1/restore", json=dict(expected_version=2, reason="恢复")
            )
            self.assertEqual(result.json()["result_version"], 3)
        self.assertEqual(self.api.get(base).json()["plan"], project["plan"])
        self.assertEqual(self.api.get(base + "/versions/2").json()["plan"], plan)
        self.assertEqual(len(self.api.get(base + "/decisions").json()), 4)

    def test_official_candidate_review(self):
        from .store import db, encode

        project = self.fixture_project()
        aid = project["id"]
        base = "/assessments/" + aid
        with db(write=True) as conn:
            data = json.loads(
                conn.execute("SELECT evaluation FROM assessments WHERE id=?", (aid,)).fetchone()[0]
            )
            data["generation"]["additional_checks"] = ["产品核查", "错误编号", "非法来源"]
            conn.execute("UPDATE assessments SET evaluation=? WHERE id=?", (encode(data), aid))
        quote = "The official test document provides a complete paragraph for the review."
        xml = f"""<html xmlns="http://www.w3.org/1999/xhtml"><head><title>L_2014096EN.01035701.xml</title></head>
          <body>DIRECTIVE 2014/35/EU<div id="art_6"><p>Article 6</p>
          <p id="art_6.tit_1">Obligations</p><p>{quote}</p></div></body></html>"""

        def provider(url, **kwargs):
            if "tools" in kwargs["json"]:
                answer = dict(
                    content=[
                        dict(
                            type="web_search_tool_result",
                            content=[
                                dict(
                                    type="web_search_result",
                                    title="Snippet only",
                                    url="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:"
                                    + code,
                                )
                                for code in ["32014L0035", "32014L0036"]
                            ],
                        ),
                        dict(
                            type="text",
                            text=encode(
                                dict(
                                    items=[
                                        dict(index=1, code="32014L0035", article=6),
                                        dict(index=2, code="32014L0036", article=6),
                                        dict(index=3, code="https://example.com", article=6),
                                    ]
                                )
                            ),
                        ),
                    ]
                )
            else:
                context = json.loads(kwargs["json"]["messages"][1]["content"])
                self.assertEqual(list(context["documents"]), ["1"])
                self.assertEqual(context["documents"]["1"]["blocks"], [quote])
                self.assertNotIn("Snippet only", str(context))
                self.assertEqual(context["product"]["hs_candidate"]["hs"], "851679")
                finding = dict(
                    index=1,
                    relevant=True,
                    segment=1,
                    title="复核",
                    explanation="待确认",
                    action="核查",
                    owner="质量",
                    task_id="material",
                )
                answer = dict(choices=[dict(message=dict(content=encode(dict(items=[finding]))))])
            return httpx.Response(200, request=httpx.Request("POST", url), json=answer)

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}), patch(
            "backend.model_log.httpx.post", side_effect=provider
        ), patch(
            "backend.discovery.resolve_celex",
            return_value=("https://publications.europa.eu/test", xml),
        ) as resolve:
            result = self.api.post(base + "/verify-checks").json()
            self.assertEqual(resolve.call_count, 2)
        first, second, third = result["items"]
        self.assertEqual(first["quote"], quote)
        self.assertNotIn("evidence", second)
        self.assertNotIn("action", third)
        self.assertEqual(self.api.post(base + "/verify-checks").status_code, 502)
        self.assertEqual(self.api.get(base).json()["supplementary_checks"], result)
        with patch("backend.discovery.search", return_value=(100, {})), patch.dict(
            os.environ, {"DEEPSEEK_API_KEY": "test"}
        ), patch("backend.discovery.fetch") as fetch:
            failed = self.api.post(base + "/verify-checks").json()["items"][0]
            fetch.assert_not_called()
            self.assertNotIn("evidence", failed)
            self.assertNotIn("action", failed)

    def test_scope_and_validation(self):
        a = self.create(product_name="未知设备")
        self.assertTrue(a["classification"]["manual_review"])
        self.assertIsNone(a["classification"]["recommendation"])
        self.assertFalse(a["questions"])
        a = self.create(destination="US")
        self.assertFalse(a["cards"])
        self.assertFalse(a["plan"]["tasks"])
        self.assertFalse(
            self.api.post("/assessments/" + a["id"] + "/events", json={"event": "A"}).json()[
                "matched"
            ]
        )
        for bad in [
            {"power": -1},
            {"electric": False},
            {"destination": "Germany"},
            {"launch_period_days": 0},
        ]:
            self.assertEqual(
                self.api.post("/assessments", json=self.product | bad).status_code, 422
            )
        self.assertEqual(self.api.get("/evidence/unknown").status_code, 404)

    def test_daily_collection_survives_restart_and_partial_failure(self):
        from fastapi import HTTPException
        from . import collection

        now = datetime.now(timezone.utc)
        project = self.fixture_project()
        other = self.fixture_project()
        paused = self.fixture_project()
        self.api.put("/assessments/" + paused["id"] + "/monitoring", json={"enabled": False})
        with patch("backend.collection.utcnow", return_value=now) as clock, patch(
            "backend.eping.check", side_effect=HTTPException(502, "WTO failed")
        ) as wto, patch(
            "backend.watch.collect", return_value={"articles_checked": 4}
        ) as news, patch(
            "backend.regulations.refresh", return_value={"verified": 11}
        ):
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda _: collection.run_due(), range(2)))
            status = self.api.get("/monitor/schedule").json()
            projects = status["results"]["projects"]
            self.assertEqual(set(projects), {project["id"], other["id"]})
            self.assertEqual(projects[project["id"]]["WTO ePing"]["error"], "WTO failed")
            self.assertEqual(projects[project["id"]]["regulations"]["verified"], 11)
            self.assertEqual(status["next_check"], (now + timedelta(days=1)).isoformat())
            clock.return_value = now + timedelta(hours=23)
            collection.run_due()
            self.assertEqual(wto.call_count, 2)
            clock.return_value = now + timedelta(days=1)
            collection.run_due()
            self.assertEqual(news.call_count, 4)

    def test_extract_only_missing_fields_with_quotes(self):
        project = self.fixture_project()
        path = "/assessments/" + project["id"]
        doc = {"documents": [{"name": "规格书", "text": "产品不支持无线功能"}]}
        fact = dict(
            field="wireless", value=False, document=1, confidence=0.9, quote="不支持无线功能"
        )

        def provider(url, **kwargs):
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={"choices": [{"message": {"content": json.dumps({"facts": [fact]})}}]},
            )

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}), patch(
            "backend.model_log.httpx.post", side_effect=provider
        ):
            result = self.api.post(path + "/extract", json=doc).json()
            self.assertFalse(result["answers"]["wireless"])
            self.assertEqual(result["answers"]["provenance"]["wireless"]["source"], "规格书")
            fact["quote"] = "无此原文"
            self.assertEqual(self.api.post(path + "/extract", json=doc).status_code, 502)
            self.assertIsNone(self.api.get(path).json()["product"]["wireless"])

    def test_hs_directory_never_supplies_regulations(self):
        kettle = self.create()
        lookup = kettle["classification"]["hs_lookup"]
        self.assertEqual(
            (lookup["provider"], lookup["hs"], lookup["parent"]), ("pyhscodes", "851679", "8516")
        )
        self.assertEqual(kettle["classification"]["regulatory_queries"], [])
        self.assertEqual(
            self.api.get("/assessments/" + kettle["id"]).json()["classification"],
            kettle["classification"],
        )

        metal = self.create(product_name="未锻轧非合金铝", hs_code="760110")
        code = metal["classification"]
        self.assertTrue(code["hs_lookup"]["cbam"])
        self.assertIsNone(code["recommendation"]["cn"])
        self.assertEqual(code["regulatory_queries"], [])
        self.assertFalse(metal["cards"])

        missing = self.create(hs_code="000000")["classification"]
        self.assertEqual(missing["hs_lookup"]["status"], "not_found")
        self.assertIsNone(missing["recommendation"])
        self.assertFalse(any(q["source"] == "pyhscodes" for q in missing["regulatory_queries"]))
        self.assertEqual(
            self.api.post("/assessments", json=self.product | {"hs_code": "85167970"}).status_code,
            422,
        )

    def test_eping_refresh_is_atomic_and_deduplicates(self):
        project = self.fixture_project()
        query = "?assessment_id=" + project["id"]

        row = dict(
            id="101",
            documentSymbol=" G/TBT/N/EU/9999 ",
            title="<p>Packaging</p>",
            distributionDate="2026-12-01",
            notifiedDocumentLink="https://members.wto.org/sample.pdf",
        )

        def page(req):
            self.assertEqual(req.url.params.get_list("countryIds"), ["U918", "C276"])
            self.assertEqual(req.headers["Ocp-Apim-Subscription-Key"], "test")
            return httpx.Response(200, json={"items": [row], "currentPage": 1, "totalCount": 1})

        client_factory = httpx.Client

        def make_client(**kwargs):
            return client_factory(transport=httpx.MockTransport(page), **kwargs)

        with patch.dict(os.environ, {"WTO_API_KEY": "test"}), patch(
            "backend.eping.httpx.Client", side_effect=make_client
        ):
            url = "/monitor/eping/refresh" + query
            self.assertEqual(self.api.post(url).json()["inserted"], 1)
            self.assertEqual(self.api.post(url).json()["unchanged"], 1)
            row["title"] = "Revised draft"
            self.assertEqual(self.api.post(url).json()["updated"], 1)
            saved = self.api.get("/monitor/eping" + query).json()
            self.assertEqual(saved["total"], 1)
            self.assertEqual(len(saved["items"][0]["matched_queries"]), 2)
            self.assertEqual(saved["items"][0]["title"], "Revised draft")

            def page(req):
                return httpx.Response(401)

            self.assertEqual(self.api.post(url).status_code, 502)
            self.assertEqual(saved, self.api.get("/monitor/eping" + query).json())

    def test_task_completion_is_versioned(self):
        project = self.fixture_project()
        self.assertEqual(self.api.get("/assessments").json()[0]["id"], project["id"])
        self.assertEqual(self.api.get("/").status_code, 200)
        base = "/assessments/" + project["id"]
        task = base + "/tasks/material"
        done = dict(expected_version=1, completed=True)
        for _ in range(2):
            self.assertEqual(self.api.put(task, json=done).json()["completed_tasks"], ["material"])
        active = self.api.get(base).json()
        self.assertEqual(active["completed_tasks"], ["material"])
        self.assertEqual(active["plan"], project["plan"])
        self.assertEqual(self.api.put(base + "/tasks/unknown", json=done).status_code, 404)
        self.assertEqual(
            self.api.put(task, json=done | {"completed": False}).json()["completed_tasks"], []
        )
        self.api.put(task, json=done)
        self.api.post(base + "/events", json={"event": "C", "remaining_days": 15})
        self.assertEqual(self.api.get(base).json()["completed_tasks"], [])
        self.assertEqual(self.api.put(task, json=done).status_code, 409)

    def test_versioned_events(self):
        a = self.fixture_project()
        url = "/assessments/" + a["id"]

        def replay(event, **kwargs):
            r = self.api.post(url + "/events", json=dict(event=event, **kwargs))
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()

        b = replay("B")
        self.assertEqual(
            (b["incremental_eur_per_unit"], b["independent_sources"], b["version"]), ("2.00", 1, 1)
        )
        self.assertFalse(replay("A", transition_exempt=True)["matched"])
        for day in (180, 60):
            self.assertFalse(replay("C", remaining_days=day)["upgrade"])
        update = replay("C", remaining_days=15)
        self.assertEqual(set(update["changed_tasks"]), {"pack", "translate"})
        replay("A")
        replay("withdrawal", withdraw_event="C")
        active = self.api.get(url).json()["plan"]["tasks"]
        self.assertEqual(next(t["priority"] for t in active if t["id"] == "pack"), "P0")
        replay("withdrawal", withdraw_event="A")
        self.assertEqual(self.api.get(url).json()["plan"], a["plan"])
        self.assertEqual(self.api.get(url + "/versions/1").json()["plan"], a["plan"])

    def test_concurrent_replay_is_idempotent(self):
        a = self.fixture_project()
        url = "/assessments/" + a["id"] + "/events"

        def submit(_):
            return self.api.post(
                url, json={"event": "A"}, headers={"Idempotency-Key": "example"}
            ).json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertEqual(len({r["id"] for r in results}), 1)
        self.assertEqual(len(self.api.get(url).json()), 1)
        self.assertEqual(
            self.api.post(
                url, json={"event": "B"}, headers={"Idempotency-Key": "example"}
            ).status_code,
            409,
        )

    def test_ai_cost_bounds(self):
        from .generator import Estimate, Option
        from .risk_center import Adjustment

        for low, high, valid in [
            (0, 0, True),
            (0, 1, False),
            (9, 9, True),
            (9, 10, False),
            (101, 111, True),
            (101, 112, False),
            (10000, 11000, True),
            (10000, 11001, False),
            (50000, 200000, False),
        ]:
            with self.subTest(low=low, high=high):
                expected = (low, high) if valid else None
                task = Estimate(
                    id="test",
                    title="检测",
                    owner="质量",
                    priority="P1",
                    days=1,
                    min_cny=low,
                    max_cny=high,
                )
                option = Option(
                    name="路径",
                    one_time_cny=[low, high],
                    duration_days=1,
                    tradeoff="复核",
                    quote_template="询价",
                )
                change = Adjustment(
                    task_id="test",
                    priority="P1",
                    action="复核",
                    extra_days=0,
                    extra_cny=[low, high],
                    basis="测试",
                )
                self.assertEqual((task.min_cny, task.max_cny), expected or (None, None))
                self.assertEqual(option.one_time_cny, expected)
                self.assertEqual(change.extra_cny, expected)

    def test_no_key_never_uses_demo_regulations(self):
        p = self.create()
        self.assertEqual(p["cards"], [])
        self.assertEqual(p["plan"]["tasks"], [])
        self.assertIsNone(p["plan"]["cost"]["one_time"])
        self.assertEqual(p["generation"]["mode"], "unavailable")
        self.assertEqual(self.api.get("/evidence").json(), [])
        audit = self.api.get("/assessments/" + p["id"] + "/model-calls").json()
        self.assertEqual(audit["attempted"], 0)

    def test_source_matching(self):
        from .discovery import matches

        code = "32024R0123"
        self.assertTrue(matches("https://eur-lex.europa.eu/eli/reg/2024/123/oj", code))
        self.assertTrue(
            matches(
                "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A02024R0123-20261212",
                code,
            )
        )
        self.assertFalse(
            matches("https://eur-lex.europa.eu.example.org/?uri=CELEX:32024R0123", code)
        )
        self.assertFalse(matches("https://eur-lex.europa.eu/eli/dir/2024/123/oj", code))
        self.assertFalse(matches("https://www.gesetze-im-internet.de/foo/__3.html", "bar"))

    def test_web_assessment_pipeline(self):
        from .store import encode

        locator = dict(index=1, title="动态发现", code="32024R0123", article="Article 9")
        url = "https://eur-lex.europa.eu/eli/reg/2024/123/oj"
        text = "A synthetic official paragraph about a product for testing only."
        xml = f"""<html xmlns="http://www.w3.org/1999/xhtml"><head><title>L_202400123EN.001.xml</title></head>
         <body>REGULATION (EU) 2024/123<div id="art_9"><p>Article 9</p><p>{text}</p></div></body></html>"""
        searches = []

        def provider(endpoint, **kwargs):
            body = kwargs["json"]
            if "多语言检索策略" in body["messages"][0]["content"]:
                data = dict(
                    choices=[
                        dict(
                            message=dict(
                                content=encode(
                                    dict(
                                        category="空气炸锅",
                                        sector="appliance",
                                        english_name="air fryer",
                                        keywords=["air fryer"],
                                        local_terms=["Heißluftfritteuse"],
                                        risk_terms=["fire"],
                                        questions=[],
                                    )
                                )
                            )
                        )
                    ]
                )
            elif "tools" in body:
                searches.append(body["messages"][0]["content"])
                self.assertEqual(body["tools"][0]["type"], "deepseek_web_search")
                self.assertIn("空气炸锅", searches[-1])
                self.assertNotIn("32024R0123", searches[-1])
                data = dict(
                    content=[
                        dict(
                            type="web_search_tool_result",
                            content=[dict(type="web_search_result", url=url, title="snippet only")],
                        ),
                        dict(
                            type="text",
                            text=encode(
                                dict(items=[locator, locator | dict(index=2, code="32024R0124")])
                            ),
                        ),
                    ]
                )
            else:
                self.assertIn("10%", body["messages"][0]["content"])
                context = json.loads(body["messages"][1]["content"])
                self.assertNotIn("snippet only", str(context))
                self.assertEqual(len(context["regulatory_evidence"]), 1)
                self.assertEqual(context["regulatory_evidence"][0]["blocks"], [text])
                output = dict(
                    cards=[
                        dict(
                            index=1,
                            segment=1,
                            topic="NEW-LAW",
                            title="动态要求",
                            status="信息不足",
                            explanation="检查",
                            owner="质量",
                            next_step="核实",
                            business_impact="确认",
                        )
                    ],
                    tasks=[
                        dict(
                            id="qa",
                            title="核查",
                            checks=[1],
                            priority="P0",
                            days=2,
                            min_cny=1000,
                            max_cny=1100,
                            owner="质量",
                            priority_reason="资料",
                            delay_impact="顺延",
                        )
                    ],
                    questions=(
                        [
                            dict(
                                field="wireless",
                                question="有无线功能吗",
                                why="确认范围",
                                checks=[1],
                            )
                        ]
                        if context["facts"]["wireless"] is None
                        else []
                    ),
                    paths=[
                        dict(
                            name="路径",
                            one_time_cny=[200, 220],
                            duration_days=7,
                            tradeoff="成本",
                            quote_template="询价",
                            remaining_risk="待复核",
                        )
                    ],
                )
                data = dict(choices=[dict(message=dict(content=encode(output)))])
            return httpx.Response(200, request=httpx.Request("POST", endpoint), json=data)

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}), patch(
            "backend.model_log.httpx.post", side_effect=provider
        ), patch("backend.discovery.resolve_celex", return_value=(url, xml)) as resolve:
            a = self.create(product_name="空气炸锅")
            base = "/assessments/" + a["id"]
            self.assertEqual(a["regulation_search"]["verified"], 1)
            self.assertEqual(a["cards"][0]["source_ids"], ["32024R0123#9"])
            self.assertEqual(
                a["classification"]["regulatory_queries"][0]["interpretation"]["quote"], text
            )
            self.assertEqual(a["plan"]["paths"][0]["one_time_cny"], [1000, 1100])
            self.assertEqual(a["plan"]["duration_days"], 2)
            self.assertEqual(len(self.api.get("/evidence").json()), 1)
            self.assertEqual(self.api.get(base + "/model-calls").json()["succeeded"], 3)
            child = self.api.post(base + "/answers", json={"wireless": False}).json()
            self.assertFalse(child["questions"])
            self.assertEqual(child["parent_id"], a["id"])
            self.assertIn('"wireless":false', searches[-1])
            self.assertIsNone(self.api.get(base).json()["product"]["wireless"])
            updated = self.api.post("/monitor/regulations/refresh").json()
            self.assertEqual(updated["verified"], 1)
            self.assertEqual(list(updated["projects"]), [child["id"]])
            self.assertEqual(resolve.call_count, 3)
            url = "https://other.example/32024R0123"
            new = self.api.post(base + "/reassess").json()
            self.assertEqual(len(searches), 4)
            self.assertEqual(resolve.call_count, 3)
            self.assertEqual(new["regulation_search"]["verified"], 0)
            self.assertFalse(new["cards"])
            self.assertEqual(self.api.get(base).json()["cards"], a["cards"])

    def test_no_tool_or_network_failure(self):
        no_tool = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.com"),
            json={"content": [{"type": "text", "text": '{"items":[]}'}]},
        )
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}), patch(
            "backend.model_log.httpx.post",
            side_effect=[no_tool, no_tool, no_tool, httpx.ReadTimeout("timeout")],
        ), patch("backend.discovery.fetch") as fetch:
            for _ in range(2):
                p = self.create()
                self.assertIn("error", p["regulation_search"])
                self.assertFalse(p["cards"])
                self.assertEqual(p["generation"]["mode"], "unavailable")
            fetch.assert_not_called()

    def test_fabricated_segments_and_task_ids_rejected(self):
        from .generator import Output, materialize

        card = dict(
            index=1,
            segment=2,
            title="测试",
            status="信息不足",
            explanation="待确认",
            owner="质量",
            next_step="核实",
            business_impact="复核",
        )
        output = Output(cards=[card], tasks=[])
        with self.assertRaises((ValueError, IndexError)):
            materialize(output, {1: dict(blocks=["body"])}, [])
        with self.assertRaises(ValueError):
            materialize(output, {2: dict(blocks=["body"])}, [])
