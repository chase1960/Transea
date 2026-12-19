"""Project-scoped web discovery. Stored search evidence is for audit, never a search input."""

import json
import os
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, HTTPException
from . import discovery
from .model_log import skipped, timestamp
from .store import db, encode

router = APIRouter(tags=["法规原文"])


def discover(aid, product, classification, purpose="regulation_search"):
    result = dict(mode="ai_web", checked_at=timestamp(), queries=[], verified=0)
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key or product["destination"] != "DE":
        result["error"] = "未配置 DeepSeek 密钥" if not key else "暂不支持该市场的官方原文核验"
        skipped(aid, purpose, result["error"])
        return result
    try:
        call_id, locs = discovery.search(
            aid, key, product=product, classification=classification, purpose=purpose
        )
        result["call_id"] = call_id
    except discovery.ERRORS as exc:
        result["error"] = "AI 联网检索失败，需重新检索（" + type(exc).__name__ + "）"
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        for loc, source in zip(locs.values(), pool.map(discovery.fetch, locs.values())):
            query = dict(
                topic=f"R{loc.index}",
                title=loc.title,
                market=product["destination"],
                hs=classification["hs_lookup"].get("hs"),
                source="DeepSeek 联网搜索",
                search_url=loc.search_url,
                call_id=call_id,
            )
            if source:
                result["verified"] += 1
                text = "\n\n".join(source.pop("blocks"))
                query.update(
                    status="已取得原文",
                    retrieval=dict(
                        **source,
                        title=loc.title,
                        source="德国联邦法律网站" if source["language"] == "de" else "欧盟出版局",
                        status="已取得原文",
                        text=text,
                    ),
                )
            else:
                query.update(
                    status="待核验",
                    retrieval=dict(
                        status="获取失败",
                        error=(
                            "官方原文下载或条号核验失败"
                            if loc.search_url
                            else "本次搜索结果缺少匹配的官方法规链接"
                        ),
                    ),
                )
            result["queries"].append(query)
    if not result["verified"]:
        result["error"] = "本次联网检索未取得可核验的官方条文，需重新检索"
    return result


def projects(aid=None):
    with db() as conn:
        if aid:
            rows = conn.execute(
                "SELECT id,product,evaluation FROM assessments WHERE id=?", (aid,)
            ).fetchall()
            if not rows:
                raise HTTPException(404, "未找到项目")
        else:
            rows = conn.execute(
                """SELECT id,product,evaluation FROM assessments a
               WHERE NOT EXISTS(SELECT 1 FROM assessments child WHERE child.parent=a.id)
               ORDER BY created DESC"""
            ).fetchall()
    return [(r["id"], json.loads(r["product"]), json.loads(r["evaluation"])) for r in rows]


@router.get("/monitor/regulations")
def latest(assessment_id: str | None = None):
    records = []
    for aid, _, ev in projects(assessment_id):
        if "monitor_search" in ev:
            record = ev["monitor_search"]
        elif "regulation_search" in ev:
            record = dict(
                **ev["regulation_search"], queries=ev["classification"]["regulatory_queries"]
            )
        else:
            continue
        records.append(dict(assessment_id=aid, **record))
    return records


@router.get("/evidence")
def evidence(market: str = "DE", q: str = "", assessment_id: str | None = None):
    items = []
    for record in latest(assessment_id):
        for row in record["queries"]:
            source = row["retrieval"]
            if row["market"] != market.upper() or not source.get("text"):
                continue
            if (
                q.casefold()
                in " ".join(
                    [source[k] for k in ("title", "regulation", "article", "text")]
                ).casefold()
            ):
                items.append(
                    dict(**source, id=source["source_id"], assessment_id=record["assessment_id"])
                )
    return items


@router.get("/evidence/{source_id}")
def lookup(source_id: str, assessment_id: str | None = None):
    for item in evidence(assessment_id=assessment_id):
        if item["id"] == source_id:
            return item
    raise HTTPException(404, "没有对应的联网核验记录")


@router.post("/monitor/regulations/refresh")
def refresh(assessment_id: str | None = None):
    summary = {}
    for aid, product, ev in projects(assessment_id):
        if product["destination"] != "DE":
            continue
        result = discover(aid, product, ev["classification"], "regulation_monitor")
        # Keep the original assessment, evidence and accepted plan immutable.
        with db(write=True) as conn:
            current = json.loads(
                conn.execute("SELECT evaluation FROM assessments WHERE id=?", (aid,)).fetchone()[0]
            )
            current["monitor_search"] = result
            conn.execute("UPDATE assessments SET evaluation=? WHERE id=?", (encode(current), aid))
        summary[aid] = {k: v for k, v in result.items() if k != "queries"}
    return dict(projects=summary, verified=sum(r["verified"] for r in summary.values()))
