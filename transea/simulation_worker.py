"""Run the existing TinyTroupe integration in an isolated process per experiment."""
from dataclasses import dataclass
import json
import sys
from pathlib import Path

from engineering.provider import configure
from engineering.simulate import public_speech, write_json

from .catalog import COMPANIES, MARKETS
from engineering.domain import Scenario, evaluate
from .research import offer_summary, price_votes, representations, supported_findings, validation_candidate

COMMIT = "8449140d1fef6be67660baff49eb4f68dead0782"


@dataclass(frozen=True)
class PublicConversation:
    """The TinyTroupe extractor receives public TALK, never the agent's private memory."""
    name: str
    speech: list[str]

    def pretty_current_interactions(self, **kwargs):
        return json.dumps(self.speech, ensure_ascii=False)


def run(spec, out):
    company = COMPANIES[spec["company"]]
    market = MARKETS[spec["market"]]
    directory = Path(out).parent
    client, metadata = configure(directory)
    from tinytroupe.agent import TinyPerson
    from tinytroupe.extraction import ResultsExtractor

    segments = {
        "C": [("Alex", "独居、关注尺寸与预算"), ("Jordan", "家庭采购、关注容量与售后"),
              ("Casey", "现有设备可替代、关注差异")],
        "B": [("Morgan", "园区运营、关注覆盖面积和维护"), ("Taylor", "物业采购、关注成本与供应"),
              ("Robin", "仓储运营、关注安全与培训")],
    }[company["type"]]
    # Keep input order from biasing every agent in the same direction.
    interviews, offer_responses, errors = [], [], []
    extractor = ResultsExtractor()
    for index, (name, segment) in enumerate(segments):
        offset = index % len(spec["offers"])
        offers = spec["offers"][offset:] + spec["offers"][:offset]
        for task in ("interview", "pricing"):
            try:
                agent = TinyPerson(f"{name}_{task}")
                agent.define("country_of_residence", {"US": "United States", "GB": "United Kingdom", "DE": "Germany"}[market["id"]])
                agent.define("occupation", {"title": "Buyer", "description": segment})
                agent.change_context(
                    f'You are a hypothetical buyer in {market["name"]}. Buyer context: {segment}. '
                    'Respond candidly in your own interest. Unknown specifications remain unknown.'
                )
                context = f'Product: {company["product"]}. Facts: {", ".join(company["facts"])}.'
                if task == "interview":
                    prompt = context + " Describe your current routine, barriers, desired features and purchase concerns."
                    fields = ["routine", "pain_points", "desired_features", "objections", "missing_information"]
                else:
                    prompt = (context + f' Each offer is for this same SKU in {market["currency"]}: '
                              + json.dumps(offers, ensure_ascii=False)
                              + ". Give one separate line per offer using its exact ID, for example offer_1: BUY. "
                              "Use BUY, INQUIRE, PASS, or UNKNOWN. State a reason after the verdict. "
                              "Evaluate each price on its own and do not omit offers.")
                actions = agent.listen_and_act(prompt, return_actions=True, communication_display=False)
                speech = public_speech(actions)
                if not speech:
                    raise ValueError("TinyTroupe returned no public response")
                if task == "interview":
                    extracted = extractor.extract_results_from_agent(
                        PublicConversation(agent.name, speech),
                        extraction_objective="Extract only supported observations from public TALK. Summarize in Chinese. Missing is null.",
                        fields=fields,
                        fields_hints={field: 'Object with value (Chinese summary) and quote (exact substring of a public TALK utterance), or null'
                                      for field in fields},
                        verbose=False,
                    )
                    findings, evidence = supported_findings(extracted, fields, speech)
                    if not findings:
                        raise ValueError("No interview statement could be supported by public evidence")
                    interviews.append({"name": name, "segment": segment, "extracted": findings,
                                       "evidence": evidence, "public_speech": speech})
                else:
                    votes = price_votes(speech, offers)
                    offer_responses.append({"name": name, "public_speech": speech, "responses": votes})
                    if any(value is None for value in votes.values()):
                        errors.append({"persona": name, "task": task, "type": "IncompletePublicVerdict"})
            except Exception as exc:
                errors.append({"persona": name, "task": task, "type": type(exc).__name__})
    prices = offer_summary(spec["offers"], offer_responses, market["currency"], market["id"], company["sku"],
                           expected=len(segments))
    if company["type"] == "C":
        for price in prices:
            if price["price"] <= 1000:
                price["contribution_usd"] = evaluate(Scenario(market=market["id"], price=price["price"],
                    freight_usd=market["base_freight_usd"]))["economics"]["contribution_usd"]
    result = {
        "source": "synthetic_llm", "sku": company["sku"], "market": market["id"], "real_responses": 0,
        "status": "complete" if not errors else "partial_failure" if interviews or offer_responses else "failed",
        "model": metadata["model"], "tinytroupe_commit": COMMIT, "interview": interviews,
        "profiles": representations(interviews), "pricing_responses": offer_responses,
        "offers": prices,
        "sample": {"planned_personas": len(segments), "interviews": len(interviews),
                   "pricing_personas": sum(any(v is not None for v in row["responses"].values())
                                           for row in offer_responses)},
        "price_recommendation": validation_candidate(prices),
        "errors": errors, "usage": client.get_cost_stats(),
    }
    write_json(Path(out), result)


if __name__ == "__main__":
    run(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2])
