"""Market experiments and explicit separation of historical and current evidence."""
from collections import Counter
from math import log, sqrt
import json
import re

from engineering.domain import ROOT

HISTORY = ROOT / "data/tinytroupe-public-sample.json"


def archived():
    with HISTORY.open(encoding="utf-8") as stream:
        result = json.load(stream)
    return result | {"source": "archive", "sku": "AF-50-DEMO", "real_responses": 0,
                     "profiles": representations(result["interview"]), "offers": []}


def representations(rows):
    """TF-IDF weights expose which stated features differentiate simulated people."""
    docs = []
    for row in rows:
        facts = row["extracted"]
        words = []
        for value in facts.values():
            for word in re.findall(r"[a-zA-Z]{3,}|[\u3400-\u9fff]+", str(value or "").lower()):
                if re.fullmatch(r"[\u3400-\u9fff]+", word):
                    words.extend(word[i:i + 2] for i in range(len(word) - 1))
                else:
                    words.append(word)
        docs.append(Counter(words))
    frequency = Counter(term for bag in docs for term in bag)
    profiles = []
    for row, bag in zip(rows, docs):
        weights = {term: count * (1 + log((1 + len(docs)) / (1 + frequency[term])))
                   for term, count in bag.items()}
        norm = sqrt(sum(weight ** 2 for weight in weights.values())) or 1
        ranked = sorted(weights, key=lambda term: (-weights[term], term))[:6]
        profiles.append({"name": row["name"], "segment": row["segment"], "facts": row["extracted"],
                         "features": [{"feature": term, "weight": round(weights[term] / norm, 3)}
                                      for term in ranked]})
    return profiles


PRICE_LINE = re.compile(
    r"^\s*(?:[-*]\s*)?\**(offer_\d+)\**\s*:\s*\**(buy|inquire|pass|unknown)\b",
    re.IGNORECASE,
)


def price_votes(public_speech, offers):
    """Count only an explicit and mutually consistent verdict in an agent's TALK."""
    votes = {offer["id"]: set() for offer in offers}
    for paragraph in public_speech:
        for line in paragraph.splitlines():
            found = PRICE_LINE.match(line)
            if found and found[1].lower() in votes:
                votes[found[1].lower()].add(found[2].lower())
    result = {}
    for offer, states in votes.items():
        decision = next(iter(states)) if len(states) == 1 else None
        result[offer] = decision if decision in {"buy", "inquire", "pass"} else None
    return result


def supported_findings(extracted, field_names, speech):
    """Keep a summary only when its quoted evidence occurs in the public interview."""
    if not isinstance(extracted, dict):
        return {}, {}
    findings, evidence = {}, {}
    for field in field_names:
        pair = extracted.get(field)
        if not isinstance(pair, dict):
            continue
        value, quote = pair.get("value"), pair.get("quote")
        if isinstance(value, str) and isinstance(quote, str) and value.strip() and quote.strip():
            quote = quote.strip()
            if any(quote in turn for turn in speech):
                findings[field] = value.strip()
                evidence[field] = quote
    return findings, evidence


def offer_summary(offers, responses, currency, market, sku, expected=None):
    expected = len(responses) if expected is None else expected
    results = []
    for offer in offers:
        readings = [row["responses"].get(offer["id"]) for row in responses]
        counts = Counter(value for value in readings if value in {"buy", "inquire", "pass"})
        answered = sum(counts.values())
        results.append(offer | {"tags": [market, sku, currency], "currency": currency,
                                "buy": counts["buy"], "inquire": counts["inquire"],
                                "pass": counts["pass"], "answered": answered, "expected": expected,
                                "unknown": max(0, expected - answered)})
    return sorted(results, key=lambda item: (-item["buy"], -item["inquire"], item["price"]))


def validation_candidate(prices):
    if not prices or any(not p["expected"] or p["unknown"] for p in prices):
        return {"status": "indeterminate", "reason": "incomplete_evidence"}
    eligible = [price for price in prices if price["buy"] > 0 and price.get("contribution_usd", 1) > 0]
    if not eligible:
        return {"status": "indeterminate", "reason": "no_positive_purchase_candidate"}
    best = eligible[0]
    tied = [p for p in eligible if (p["buy"], p["inquire"]) == (best["buy"], best["inquire"])]
    if len(tied) > 1:
        return {"status": "indeterminate", "reason": "tied_evidence"}
    return {"status": "candidate", "offer_id": best["id"], "price": best["price"],
            "currency": best["currency"], "reason": "synthetic_validation_only"}
