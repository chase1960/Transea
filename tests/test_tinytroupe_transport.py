"""Offline integration only. Scripted test replies are never research outputs."""
import json
import uuid

import httpx
from openai import OpenAI

from engineering.domain import load_fixture
from engineering.provider import ROOT, configure
from engineering.simulate import make_person, public_speech


def test_real_tinytroupe_sampling_actions_extraction_and_save_with_mock_transport(monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-not-a-real-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.siliconflow.cn/v1")
    client, _ = configure(tmp_path)
    from tinytroupe.extraction import ResultsExtractor

    calls = []

    def handler(request):
        payload = json.loads(request.content)
        stage = len(calls) % 3
        calls.append(payload)
        assert "max_completion_tokens" not in payload
        assert payload["max_tokens"] == 6144
        if stage == 0:
            assert payload["response_format"] == {"type": "json_object"}
            content = {"options": [{"id": 1, "probability": 1.0, "action_type": "TALK", "description": "Reject both concepts and do not buy."}]}
        elif stage == 1:
            assert payload["response_format"] == {"type": "json_object"}
            content = {"reasoning": "Follow the selected rejection in this offline test.", "actions": [{"type": "THINK", "content": "Private unit test thought, not public evidence.", "target": ""}, {"type": "TALK", "content": "I choose NEITHER. Purchase intent NO. I already have an oven.", "target": ""}, {"type": "DONE", "content": "", "target": ""}], "cognitive_state": {"goals": "", "context": ["A unit test interview just ended."], "attention": "Finished answering", "emotions": "neutral"}}
        else:
            content = {"choice": "NEITHER", "purchase_intent": "NO", "justification": "已有烤箱"}
        return httpx.Response(200, json={"id": "test-response", "object": "chat.completion", "created": 1, "model": payload["model"], "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(content)}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}})

    transport_client = OpenAI(api_key="test-only", base_url="https://offline.invalid/v1", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(type(client), "_setup_from_config", lambda self: setattr(self, "client", transport_client))
    for scenario in ("interview", "concept"):
        person = make_person(load_fixture()["personas"][0], scenario + uuid.uuid4().hex)
        actions = person.listen_and_act("For this unit test, state your choice and purchase intent.", return_actions=True, communication_display=False)
        assert public_speech(actions) == ["I choose NEITHER. Purchase intent NO. I already have an oven."]
        extracted = ResultsExtractor().extract_results_from_agent(person, extraction_objective="Extract only public TALK. Missing answers stay null.", fields=["choice", "purchase_intent", "justification"])
        assert extracted["choice"] == "NEITHER"
        assert extracted["purchase_intent"] == "NO"
        path = tmp_path / f"{scenario}.json"
        person.save_specification(str(path), include_memory=True, include_mental_state=True)
        assert path.is_file()
    assert len(calls) == 6
    assert client.get_cost_stats()["model_calls"] == 6
