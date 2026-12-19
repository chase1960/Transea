"""Industry signals matched against multilingual project profiles."""

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx
from fastapi import APIRouter, HTTPException, Query

from .store import db, encode
from . import batches, feeds, strategy

router = APIRouter(tags=["潜在风险观察"])
APPLIA = "https://www.applia-europe.eu"
INDEX = APPLIA + "/news"
TOPICS = {
    "WEEE": re.compile(r"\bWEEE\b|waste electrical and electronic equipment", re.I),
    "OP": re.compile(
        r"\b(?:economic operators?|authorised representatives?|authorized representatives?)\b", re.I
    ),
    "PACK": re.compile(r"\b(?:packaging|PPWR)\b", re.I),
}


def source_url(raw):
    parsed = urlsplit(urljoin(INDEX, raw))
    path = parsed.path.rstrip("/")
    if (
        parsed.scheme != "https"
        or parsed.netloc not in {"www.applia-europe.eu", "applia-europe.eu"}
        or not re.fullmatch(r"/news/[a-z0-9]+(?:-[a-z0-9]+)*", path)
        or path.rsplit("/", 1)[1].isdigit()
    ):
        return None
    return APPLIA + path


def read_source(client):
    response = client.get(INDEX)
    response.raise_for_status()
    index = BeautifulSoup(response.content, "html.parser")
    urls = dict.fromkeys(
        url for a in index.select("main a[href]") if (url := source_url(a["href"]))
    )
    if not urls:
        raise ValueError("新闻目录没有可识别的文章链接")
    pages = {}

    def page_at(url):
        if url not in pages:
            page = client.get(url)
            page.raise_for_status()
            pages[url] = BeautifulSoup(page.content, "html.parser")
        return pages[url]

    records = []
    for url in urls:
        doc = page_at(url)
        canonical = doc.select_one('link[rel~="canonical"][href]')
        original = source_url(canonical["href"]) if canonical else url
        if not original:
            raise ValueError("无法确认原始出处")
        if original != url:
            doc = page_at(original)
            canonical = doc.select_one('link[rel~="canonical"][href]')
            if canonical and source_url(canonical["href"]) != original:
                raise ValueError("原文 canonical 不一致")
        heading = doc.select_one("article h1")
        body = doc.select_one("article .prose")
        date_tag = doc.select_one('meta[property="article:published_time"]')
        if not (heading and body and date_tag):
            raise ValueError("原文缺少标题、正文或发布日期")
        published = datetime.fromisoformat(date_tag.get("content", "").replace("Z", "+00:00"))
        if published.tzinfo is None:
            raise ValueError("无法确认发布时间")
        # Keep exact supporting sentences. Exclude menus and related-article teasers.
        title = heading.get_text(" ", strip=True)
        paragraphs = [p.get_text(" ", strip=True) for p in body.select("p, h2, h3")]
        if not any(paragraphs):
            raise ValueError("正文为空")
        evidence = {}
        for paragraph in paragraphs:
            for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
                for topic, pattern in TOPICS.items():
                    if topic not in evidence and pattern.search(sentence):
                        evidence[topic] = sentence
        records.append(
            (
                url,
                original,
                dict(
                    title=title,
                    published=published.astimezone(timezone.utc).isoformat(),
                    excerpt=" ".join(paragraphs)[:1200],
                    evidence=evidence,
                ),
            )
        )
    return records


@router.post("/monitor/watch/refresh")
def refresh_watch():
    started = datetime.now(timezone.utc).isoformat()
    try:
        with httpx.Client(timeout=15) as client:
            records = read_source(client)
        error = None
    except (httpx.HTTPError, ValueError) as exc:
        records = []
        error = str(exc)[:300]
    with db(write=True) as conn:
        last = conn.execute("SELECT * FROM watch_checks WHERE source='APPLiA'").fetchone()
        if last and last["checked_at"] >= started:
            raise HTTPException(409, "已有并发检查完成，请重新刷新")
        changed = 0
        for url, original, record in records:
            payload = encode(record)
            latest = conn.execute(
                "SELECT revision,payload FROM watch_versions WHERE original_url=? ORDER BY revision DESC LIMIT 1",
                (original,),
            ).fetchone()
            if latest is None or latest["payload"] != payload:
                conn.execute(
                    "INSERT INTO watch_versions VALUES (?,?,?,?)",
                    (original, latest["revision"] + 1 if latest else 1, started, payload),
                )
                changed += 1
            conn.execute("INSERT OR REPLACE INTO watch_mentions VALUES (?,?)", (url, original))
        last_ok = (last["last_success"] if last else None) if error else started
        conn.execute(
            "INSERT OR REPLACE INTO watch_checks VALUES ('APPLiA',?,?,?)", (started, last_ok, error)
        )
    if error:
        raise HTTPException(502, f"APPLiA 检查失败，保留上次数据。{error}")
    return dict(
        source="APPLiA",
        index=INDEX,
        checked_at=started,
        articles_checked=len(records),
        new_or_revised=changed,
    )


def applia(aid, profile):
    terms = strategy.unique(
        profile["keywords"]
        + profile["local_terms"]
        + ["home appliance", "household appliance", "domestic appliance"]
    )

    def load():
        summary = refresh_watch()
        result = []
        with db() as conn:
            for row in conn.execute(
                """SELECT v.*, (SELECT count(*) FROM watch_mentions m WHERE m.original_url=v.original_url) AS mentions
                FROM watch_versions v WHERE revision=(SELECT MAX(v2.revision) FROM watch_versions v2
                WHERE v2.original_url=v.original_url) ORDER BY original_url"""
            ):
                article = json.loads(row["payload"])
                matched = feeds.hits(article["title"] + " " + article.get("excerpt", ""), terms)
                if matched:
                    result.append(
                        dict(
                            source="APPLiA",
                            original_url=row["original_url"],
                            revision=row["revision"],
                            mention_urls=row["mentions"],
                            independent_sources=1,
                            matched_queries=matched,
                            **article,
                        )
                    )
        return summary, result

    return batches.collect(aid, "APPLiA", dict(terms=terms, market="EU", index=INDEX), load)


def collect(aid, profile):
    output = {}
    if "APPLiA" in feeds.sources(profile):
        output["APPLiA"] = applia(aid, profile)
    return output | feeds.collect(aid, profile)


def candidates(conn, aid, profile, days=90):
    today = datetime.now(timezone.utc).date()
    since = (today - timedelta(days=days - 1)).isoformat()
    until = (today + timedelta(days=1)).isoformat()
    items = []
    for name in ["WTO ePing", *feeds.sources(profile)]:
        items.extend(batches.records(conn, aid, name, since, until))
    result = feeds.deduplicate(items)
    return [item | dict(source_id=f"S{i}") for i, item in enumerate(result, 1)]


@router.get("/assessments/{assessment_id}/watch")
def project_watch(assessment_id: str, days: int = Query(90, ge=1, le=365)):
    with db() as conn:
        profile = strategy.get(conn, assessment_id)
        selected = feeds.sources(profile)
        return dict(
            strategy=profile,
            days=days,
            selected_sources=selected,
            coverage_note=(
                "行业和舆情仅覆盖列出的订阅，缺失或失败不代表无风险"
                if selected
                else "该市场和行业未配置可用订阅，仅覆盖 WTO"
            ),
            sources=batches.coverage(conn, assessment_id),
            items=candidates(conn, assessment_id, profile, days),
        )
