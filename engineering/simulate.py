"""Two real TinyTroupe experiments adapted from the official example notebooks."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from engineering.provider import ROOT, configure


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def public_speech(actions):
    return [entry["action"]["content"] for entry in actions if entry.get("action", {}).get("type") == "TALK"]


def make_person(spec, suffix):
    from tinytroupe.agent import TinyPerson
    person = TinyPerson(f"{spec['name']}_{suffix}")
    person.define("age", spec["age"])
    person.define("nationality", "American")
    person.define("country_of_residence", "United States")
    person.define("occupation", {"title": spec["occupation"], "description": spec["profile"]})
    person.define("personality", {"traits": ["Answer candidly in your own voice, including doubts and refusal to buy. Do not try to help the researcher sell the product."]})
    person.change_context("You are taking part in a remote research interview about a hypothetical air fryer for the US market. You are not a procurement professional. No product has been purchased or used during this interview.")
    return person


def run(scenario="all", limit=3):
    os.chdir(ROOT)
    fixture = json.loads((ROOT / "data/air_fryer.json").read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = ROOT / "outputs" / stamp
    out.mkdir(parents=True)
    write_json(out / "input.json", fixture)
    locked = json.loads((ROOT / "repositories.lock.json").read_text(encoding="utf-8"))
    commit = next(entry["commit"] for entry in locked if entry["name"] == "TinyTroupe")
    metadata = {"model": os.getenv("SIM_MODEL", "not_configured"), "tinytroupe_commit": commit, "created_at": datetime.now(timezone.utc).isoformat(), "market": "US", "source_type": "synthetic_llm", "status": "running", "input_is_hypothetical": True, "real_human_responses": 0}
    result = {"metadata": metadata, "interview": [], "concept_test": [], "errors": []}
    write_json(out / "results.json", result)
    try:
        client, provider_metadata = configure(out)
        metadata.update(provider_metadata)
        # Fail once and visibly on missing funds/credentials before creating
        # six agents. This small chat checks connectivity, not model quality.
        client._setup_from_config()
        token_parameter = "max_tokens" if metadata["adapter"].startswith("JSON mode") else "max_completion_tokens"
        extra = {"extra_body": {"thinking": {"type": "disabled"}}} if metadata.get("thinking") == "disabled" else {}
        probe = client.client.chat.completions.create(model=metadata["model"], messages=[{"role": "user", "content": "Reply only OK."}], **{token_parameter: 16}, **extra)
        metadata["preflight_usage"] = probe.usage.model_dump() if probe.usage else None
        metadata["resolved_model"] = probe.model
        write_json(ROOT / "outputs/api-diagnostic.json", {"status": "connected", "provider": metadata["provider"], "model": metadata["model"], "message": "模型连接正常；完整模拟状态以运行记录为准。", "observed_at": datetime.now(timezone.utc).isoformat()})
    except Exception as exc:
        metadata["status"] = "failed"
        result["errors"].append({"scenario": "preflight", "error": f"{type(exc).__name__}: {exc}"})
        write_json(ROOT / "outputs/api-diagnostic.json", {"status": "blocked", "provider": metadata.get("provider"), "http_status": getattr(exc, "status_code", None), "message": f"{type(exc).__name__}: {exc}", "observed_at": datetime.now(timezone.utc).isoformat()})
        write_json(out / "results.json", result)
        render_report(out, result)
        print(f"Model preflight failed: {type(exc).__name__}: {exc}", flush=True)
        print(f"Results: {out}", flush=True)
        return out, result
    from tinytroupe.extraction import ResultsExtractor
    extractor = ResultsExtractor()
    scenarios = ["interview", "concept"] if scenario == "all" else [scenario]
    for task in scenarios:
        for spec in fixture["personas"][:limit]:
            print(f"Running {task}: {spec['name']}", flush=True)
            # New agents in each experiment prevent interview priming from
            # contaminating the A/B concept experiment.
            if task == "interview":
                prompt = "Please describe your current cooking routine, what is inconvenient, and whether an air fryer has any role in your kitchen. What would stop you buying one, and what information would you need? Do not invent experience using this hypothetical product. Answer in English, in at most 180 words."
                objective = "Summarize only the agent's public TALK: current routine, pain points, objections, missing information, and willingness to consider an air fryer. Preserve rejection and conditions. Do not infer from private thoughts or the interviewer's question. Missing answers must be null. Write the summaries in Chinese."
                fields = ["routine", "pain_points", "objections", "missing_information", "consideration"]
                hints = {field: "Chinese summary of stated public speech only, or null if not stated." for field in fields}
            else:
                p = fixture["product"]
                prompt = f"Compare two listing headline/body concepts for the SAME hypothetical air fryer. Both have identical price USD 69.99, 5 L capacity, 1500 W, 120 V/60 Hz, US plug, a removable non-stick basket, and footprint {p['width_cm']} x {p['depth_cm']} cm. Dishwasher suitability, warranty, coating evidence and performance tests are not supplied. Neither version implies those benefits.\n" + "\n".join(f"{c['id']}: {c['headline']} {c['body']}" for c in fixture["concepts"]) + "\nWhich communicates more clearly for YOU: A, B, or NEITHER? A preference does not mean you will buy. State purchase intent separately as YES, MAYBE or NO, with reasons, objections and unanswered questions. You may reject both. Do not invent product tests or certifications. Answer in English, at most 180 words."
                objective = "Extract only this agent's public TALK about the two concepts. Concept choice and purchase intent are separate. Do not infer a choice, intent or justification from private thoughts. Missing or ambiguous answers must be null. Summarize justifications, objections and missing information in Chinese, preserving any conditions."
                fields = ["choice", "purchase_intent", "justification", "objections", "missing_information"]
                hints = {"choice": "Exactly A, B, NEITHER, or null. Never force a preference.", "purchase_intent": "Exactly YES, MAYBE, NO, or null.", "justification": "Chinese summary, or null.", "objections": "Chinese summary, or null.", "missing_information": "Chinese summary, or null."}
            try:
                person = make_person(spec, task)
                actions = person.listen_and_act(prompt, return_actions=True, communication_display=False)
                speech = public_speech(actions)
                extracted = extractor.extract_results_from_agent(person, extraction_objective=objective, fields=fields, fields_hints=hints, verbose=False)
                if not speech or not isinstance(extracted, dict):
                    raise ValueError("No public speech or usable extraction; this response cannot be counted.")
                if task == "concept":
                    if extracted.get("choice") not in ("A", "B", "NEITHER", None):
                        raise ValueError("Invalid concept choice in extraction")
                    if extracted.get("purchase_intent") not in ("YES", "MAYBE", "NO", None):
                        raise ValueError("Invalid purchase intent in extraction")
                row = {"persona_id": spec["id"], "name": spec["name"], "segment": spec["segment"], "prompt": prompt, "public_speech": speech, "extracted": extracted}
                result["interview" if task == "interview" else "concept_test"].append(row)
                # Save full agent state separately. The public report only shows TALK.
                person.save_specification(str(out / f"{spec['id']}_{task}_agent.json"), include_memory=True, include_mental_state=True)
            except Exception as exc:
                result["errors"].append({"scenario": task, "persona": spec["id"], "error": f"{type(exc).__name__}: {exc}"})
                print(f"Failed {task}/{spec['id']}: {type(exc).__name__}: {exc}", flush=True)
            write_json(out / "results.json", result)
    valid_choices = [r["extracted"].get("choice") for r in result["concept_test"]]
    result["summary"] = {"concept_counts": dict(Counter(v for v in valid_choices if v is not None)), "missing_choice_count": sum(v is None for v in valid_choices), "concept_responses": len(valid_choices), "requested_personas_per_scenario": min(limit, len(fixture["personas"])), "interpretation": "Purposefully specified hypothetical personas; counts are not population estimates or real purchase rates. One joint presentation of A/B, not a randomized causal test."}
    metadata["status"] = "complete" if not result["errors"] else "partial_failure"
    metadata["usage"] = client.get_cost_stats()
    write_json(out / "results.json", result)
    render_report(out, result)
    # Never replace a successful full run with a partial or smoke run.
    if scenario == "all" and limit == 3 and metadata["status"] == "complete":
        write_json(ROOT / "outputs/latest.json", {"run": stamp})
    print(f"Results: {out}", flush=True)
    return out, result


def render_report(out, result):
    lines = ["# 空气炸锅外贸：美国消费者模拟", "", "这是 LLM 合成反馈，画像、产品、成本均为演示假设。真人反馈：0。", "", f"模型：{result['metadata']['model']}；状态：{result['metadata']['status']}", ""]
    for key, title in [("interview", "示例一：消费者访谈"), ("concept_test", "示例二：同价文案 A/B 概念测试")]:
        lines += [f"## {title}", ""]
        for row in result[key]:
            lines += [f"### {row['name']} · {row['segment']}", "", *[f"> {s}" for s in row["public_speech"]], "", "```json", json.dumps(row["extracted"], ensure_ascii=False, indent=2), "```", ""]
    lines += ["## 完整性与调用记录", "", "```json", json.dumps({"summary": result.get("summary"), "errors": result["errors"], "usage": result["metadata"].get("usage")}, ensure_ascii=False, indent=2), "```", "", "后续应招募目标市场真人，保持产品、价格、规格一致，单独检验文案；再单独测试价格与容量。"]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=["all", "interview", "concept"], default="all")
    parser.add_argument("--limit", type=int, choices=[1, 2, 3], default=3)
    args = parser.parse_args()
    _, result = run(args.scenario, args.limit)
    raise SystemExit(1 if result["errors"] else 0)
