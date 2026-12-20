"""Check the embedded controls against isolated stores, without online services."""
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from transea.app import app
from hegui.backend import main, store


class EmbeddedReview(TestCase):
    def test_isolation_progress_and_history(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {
                "TRANSEA_PLATFORM_DB": str(Path(directory) / "platform.db"),
                "TRANSEA_DB": str(Path(directory) / "review.db"),
                "TRANSEA_EMBEDDED_WORKERS": "0",
                "TRANSEA_HEGUI_AUTO_COLLECT": "0",
                "DEEPSEEK_API_KEY": "",
            }), TestClient(app) as client:
                prefix = "/api/hearth/compliance"
                result = client.post(prefix, json={"market": "US", "approved": True})
                self.assertEqual(result.status_code, 200, result.text)
                row = client.get(prefix + "/history").json()[0]
                base = prefix + "/" + row["id"] + "/review"
                for suffix in ["", "/versions", "/versions/1", "/decisions", "/model-calls", "/schedule"]:
                    response = client.get(base + suffix)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(client.get(base.replace("hearth", "sweep") + suffix).status_code, 404)
                for suffix in ["/reassess", "/answers", "/extract", "/verify-checks", "/risk-center"]:
                    self.assertEqual(client.post(base + suffix, json={"approved": False}).status_code, 422)
                project_id = row["report"]["id"]
                # An offline assessment can have no tasks. Seed a task only in this test database.
                plan = main.read(project_id)["plan"]
                plan["tasks"] = [{"id": "material"}]
                with store.db(write=True) as conn:
                    conn.execute("UPDATE versions SET plan=? WHERE assessment=?", (store.encode(plan), project_id))
                progress = {"expected_version": 1, "completed": True}
                task = base + "/tasks/material"
                self.assertEqual(client.put(task, json=progress).json()["completed_tasks"], ["material"])
                self.assertEqual(client.get(base).json()["completed_tasks"], ["material"])
                self.assertEqual(client.put(task, json={**progress, "expected_version": 2}).status_code, 409)
                self.assertEqual(client.put(task.replace("hearth", "sweep"), json=progress).status_code, 404)
                client.put(task, json={**progress, "completed": False})
                self.assertEqual(client.get(base).json()["completed_tasks"], [])
                other = {"approved": True, "answers": {"destination": "DE"}}
                self.assertEqual(client.post(base + "/answers", json=other).status_code, 422)
