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


def offer_summary(offers, responses, currency, market, sku):
    results = []
    for offer in offers:
        readings = [row["responses"].get(offer["id"]) for row in responses]
        counts = Counter(value for value in readings if value in {"buy", "inquire", "pass"})
        results.append(offer | {"tags": [market, sku, currency], "currency": currency,
                                "buy": counts["buy"], "inquire": counts["inquire"],
                                "pass": counts["pass"], "unknown": len(readings) - sum(counts.values())})
    return sorted(results, key=lambda item: (-item["buy"], -item["inquire"], item["price"]))
