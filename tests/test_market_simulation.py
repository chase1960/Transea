"""Exercise Transea's offers with genuine TinyTroupe agents and an offline model."""
import json

import httpx
from openai import OpenAI

from engineering.provider import configure
from transea import simulation_worker


def test_pricing_and_personas_share_the_same_simulation(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.siliconflow.cn/v1")
    client, metadata = configure(tmp_path)
    calls = []

    def respond(request):
        payload = json.loads(request.content)
        messages = payload["messages"]
        stage = len(calls) % 3
        calls.append(payload)
        if stage == 0:
            result = {"options":[{"id":1,"probability":1.0,"action_type":"TALK",
                                  "description":"State what would affect a purchase."}]}
        elif stage == 1:
            result = {"reasoning":"Testing the public answer.",
                      "actions":[{"type":"TALK","content":"I would buy the first and inquire on the second.","target":""},
                                 {"type":"DONE","content":"","target":""}],
                      "cognitive_state":{"goals":"","context":["Test conversation"],
                                         "attention":"Finished","emotions":"Neutral"}}
        elif "offer_1" in messages[-1]["content"]:
            result = {"offer_1":"buy", "offer_2":"inquire", "rationale":"第一档愿意购买"}
        else:
            result = {"routine":"每天做饭","pain_points":"清洗麻烦","desired_features":"拆洗方便"}
        return httpx.Response(200, json={
            "id":"offline","object":"chat.completion","created":1,"model":payload["model"],
            "choices":[{"index":0,"message":{"role":"assistant","content":json.dumps(result)},
                        "finish_reason":"stop"}],
            "usage":{"prompt_tokens":100,"completion_tokens":20,"total_tokens":120},
        })

    with OpenAI(api_key="test-only", base_url="https://offline.invalid/v1", max_retries=0,
                http_client=httpx.Client(transport=httpx.MockTransport(respond))) as offline:
        monkeypatch.setattr(type(client), "_setup_from_config", lambda self: setattr(self, "client", offline))
        monkeypatch.setattr(simulation_worker, "configure", lambda path: (client, metadata))
        output = tmp_path / "result.json"
        simulation_worker.run({"company":"hearth", "market":"US",
                               "offers":[{"id":"offer_1","price":49.99},{"id":"offer_2","price":69.99}]}, output)
    result = json.loads(output.read_text("utf-8"))
    assert result["status"] == "complete", result
    assert len(result["profiles"]) == 3
    assert result["offers"][0]["buy"] == result["offers"][1]["inquire"] == 3
    assert result["offers"][0]["tags"] == ["US", "AF-50-DEMO", "USD"]
    assert result["real_responses"] == 0
    assert len(calls) == 18
