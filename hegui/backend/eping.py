"""Live WTO ePing searches scoped to each project's market and confirmed facts."""

import json
import os
from datetime import date, datetime, timezone, timedelta
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Query

from .store import db
from . import batches, strategy

router = APIRouter(prefix="/monitor/eping", tags=["WTO ePing"])
BASE = "https://api.wto.org/eping/"


class TextContent(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    parser = TextContent()
    parser.feed(value or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def notice(item):
    symbol = (item.get("documentSymbol") or "").strip()
    identifier = item.get("id")
    if not isinstance(identifier, (int, str)) or not str(identifier).strip() or not symbol:
        raise ValueError("通报缺少 ID 或文号")
    links = []
    for link in (item.get("notifiedDocumentLink") or "").split(","):
        link = link.strip()
        if urlsplit(link).scheme in {"https", "http"} and urlsplit(link).hostname:
            links.append(link)
    dol = item.get("dolLink") or ""
    url = next(
        (
            link
            for link in [dol, *links]
            if urlsplit(link).scheme == "https"
            and (urlsplit(link).hostname or "").endswith(".wto.org")
        ),
        None,
    )
    return dict(
        id=str(identifier),
        document_symbol=symbol,
        source="WTO ePing",
        review_status="待核实适用范围与生效状态",
        notifying_member=item.get("notifyingMember"),
        member_code=item.get("notifyingMemberCode"),
        distributed=item.get("distributionDate") or "",
        notification_type=item.get("notificationType"),
        title=plain(item.get("title")),
        description=plain(item.get("description")),
        products=plain(item.get("productsFreeText")),
        hs_codes=item.get("hsCodes") or [],
        hs_text=item.get("hsCodeText"),
        comment_deadline=item.get("commentDeadlineDate"),
        proposed_adoption=item.get("proposedAdoptionDate") or item.get("proposedAdoptionDateText"),
        proposed_entry_into_force=item.get("proposedEntryIntoForceDate")
        or item.get("proposedEntryIntoForceDateText"),
        version=item.get("version"),
        official_url=url,
        dol_reference=dol,
        notified_document_links=links,
    )


def fetch(key, start, end, members, searches):
    notices = {}
    with httpx.Client(
        base_url=BASE,
        headers={"Ocp-Apim-Subscription-Key": key},
        timeout=25,
        follow_redirects=False,
    ) as client:
        for field, term in searches:
            page = 1
            seen = 0
            while True:
                params = {
                    "language": "1",
                    "countryIds": members,
                    "distributionDateFrom": start,
                    "distributionDateTo": end,
                    "page": page,
                    "pageSize": 100,
                    field: term,
                }
                response = client.get("notifications/search", params=params)
                response.raise_for_status()
                data = response.json()
                items = data["items"]
                if not isinstance(items, list) or data["currentPage"] != page:
                    raise ValueError("WTO 分页结构异常")
                for item in items:
                    record = notice(item)
                    if record["member_code"] and record["member_code"] not in members:
                        continue
                    if not record["distributed"]:
                        raise ValueError("通报缺少发布日期")
                    current = notices.setdefault(record["id"], record | {"matched_queries": []})
                    if term not in current["matched_queries"]:
                        current["matched_queries"].append(term)
                seen += len(items)
                if seen >= data["totalCount"]:
                    break
                if not items or page >= 20:
                    raise ValueError("查询窗口结果未完整取得，请缩小天数重试")
                page += 1
    return notices


def check(assessment_id, profile, days=90, through=None):
    end = through or datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    searches = [("freeText", term) for term in profile["keywords"]]
    if profile["hs"]:
        searches.append(("hs", profile["hs"]))
    conditions = dict(
        source="WTO ePing",
        members=profile["members"],
        market=profile["market"],
        domain="TBT/SPS",
        searches=[{field: term} for field, term in searches],
        hs_status=profile["hs_status"],
        window_from=start.isoformat(),
        window_to=end.isoformat(),
    )

    def load():
        key = os.getenv("WTO_API_KEY")
        if not key:
            raise HTTPException(503, "未配置 WTO_API_KEY")
        if not searches:
            raise HTTPException(422, "无可用监控关键词")
        try:
            notices = fetch(key, start.isoformat(), end.isoformat(), profile["members"], searches)
        except httpx.HTTPStatusError as exc:
            raise HTTPException(502, f"WTO HTTP {exc.response.status_code}") from None
        return {}, [
            dict(
                source="WTO ePing",
                original_url=n["official_url"],
                published=n["distributed"],
                document_symbol=n["document_symbol"],
                title=n["title"],
                details=n,
            )
            for n in notices.values()
        ]

    return batches.collect(assessment_id, "WTO ePing", conditions, load)


@router.post("/refresh")
def refresh(assessment_id: str, days: int = Query(90, ge=1, le=90), through: date | None = None):
    result = check(assessment_id, strategy.ensure(assessment_id), days, through)
    if result["status"] == "error":
        raise HTTPException(502, result["error"])
    return result


@router.get("")
def list_notices(
    assessment_id: str, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)
):
    with db() as conn:
        strategy.get(conn, assessment_id)
        last = batches.latest(conn, assessment_id, "WTO ePing", True)
        items = json.loads(last["records"]) if last else []
        return dict(
            source="WTO ePing",
            total=len(items),
            last_sync=json.loads(last["summary"]) if last else None,
            items=[r["details"] for r in items[offset : offset + limit]],
        )
