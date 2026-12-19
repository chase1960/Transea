"""Fetch actual public UN Comtrade data using the downloaded official SDK."""
from datetime import datetime, timezone
import json
import sys
import time
from urllib.parse import urlencode
from engineering.domain import ROOT, load_fixture


def fetch():
    sys.path.insert(0, str(ROOT / "vendor/comtradeapicall/src"))
    import comtradeapicall
    fixture = load_fixture()
    years = [2023, 2024]
    records = []

    def one(market, year):
        query = dict(typeCode="C", freqCode="A", clCode="HS", period=str(year), reporterCode=market["reporter"], cmdCode="851660", flowCode="M", partnerCode="0", partner2Code="0", customsCode="C00", motCode="0", maxRecords=500, includeDesc=True)
        url = "https://comtradeapi.un.org/public/v1/preview/C/A/HS?" + urlencode({k: v for k, v in query.items() if k not in ("typeCode", "freqCode", "clCode")})
        row = {"market": market["id"], "year": year, "source_url": url, "query": query, "retrieved_at": datetime.now(timezone.utc).isoformat()}
        try:
            df = comtradeapicall.previewFinalData(**query)
            raw = json.loads(df.to_json(orient="records")) if df is not None else []
            # Reject ambiguous multiple rows rather than accidentally double-counting.
            matches = [r for r in raw if str(r.get("cmdCode")) == "851660" and str(r.get("partnerCode")) == "0" and str(r.get("reporterCode")) == market["reporter"] and str(r.get("period")) == str(year) and r.get("flowCode") == "M"]
            value = matches[0].get("primaryValue") if len(matches) == 1 else None
            row.update({"status": "observed" if isinstance(value, (int, float)) and value >= 0 else "missing", "import_usd": value, "raw": raw})
        except Exception as exc:
            row.update({"status": "unavailable", "import_usd": None, "error": f"{type(exc).__name__}: {exc}"})
        return row

    # The public endpoint throttles bursts. Serial queries and bounded retries
    # preserve missing records instead of presenting rate limits as zero imports.
    for market in fixture["markets"]:
        for year in years:
            record = one(market, year)
            for _ in range(2):
                if "HTTP 429" not in record.get("error", ""):
                    break
                time.sleep(4)
                record = one(market, year)
            records.append(record)
            print(f"Comtrade {record['market']}/{record['year']}: {record['status']}", flush=True)
            time.sleep(1.1)
    output = {"source": "UN Comtrade public preview via official comtradeapicall SDK", "hs_code": "851660", "scope_warning": fixture["product"]["hs_note"], "years": years, "records": sorted(records, key=lambda r: (r["market"], r["year"])), "ranking": "No composite market ranking: audience, competition, verified costs and classification still missing."}
    (ROOT / "data/trade.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


if __name__ == "__main__":
    fetch()
