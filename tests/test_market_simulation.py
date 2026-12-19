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
        stage = len(calls) % 5
        calls.append(payload)
        if stage in {0, 3}:
            result = {"options":[{"id":1,"probability":1.0,"action_type":"TALK",
                                  "description":"State what would affect a purchase."}]}
        elif stage in {1, 4}:
            public = ("I cook every day. Cleaning the basket takes time." if stage == 1 else
                      "offer_1: BUY because of the price.\n" "offer_2: INQUIRE about durability.")
            result = {"reasoning":"Testing the public answer.",
                      "actions":[{"type":"THINK","content":"PRIVATE_TEST_MARKER","target":""},
                                 {"type":"TALK","content":public,"target":""},
                                 {"type":"DONE","content":"","target":""}],
                      "cognitive_state":{"goals":"","context":["Test conversation"],
                                         "attention":"Finished","emotions":"Neutral"}}
        else:
            assert "PRIVATE_TEST_MARKER" not in messages[-1]["content"]
            assert "I cook every day." in messages[-1]["content"]
            result = {"routine":{"value":"每天做饭","quote":"I cook every day."},
                      "pain_points":{"value":"清洗需要时间","quote":"Cleaning the basket takes time."},
                      "objections":{"value":"无依据的猜测","quote":"This was never said."}}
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
    assert "objections" not in result["profiles"][0]["facts"]
    assert result["interview"][0]["evidence"]["routine"] == "I cook every day."
    assert result["price_recommendation"]["offer_id"] == "offer_1"
    assert len(calls) == 15
