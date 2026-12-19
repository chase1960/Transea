"""Curated RSS endpoints only. Search fresh feeds with TrendRadar's search_rss tool."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from bs4 import BeautifulSoup
import feedparser
import httpx

from . import batches, strategy

# The model selects a sector, never a URL to request.
FEEDS = {
    "BEUC": ("EU", (), "https://www.beuc.eu/rss.xml"),
    "EFSA": ("EU", ("food",), "https://www.efsa.europa.eu/en/rss/news"),
    "Stiftung Warentest": ("DE", (), "https://www.test.de/rss/alles/"),
    "Rückrufe": ("DE", (), "https://www.rueckrufe.net/feed/"),
    "ElektroWirtschaft": (
        "DE",
        ("appliance", "electronics"),
        "https://www.elektrowirtschaft.de/feed/",
    ),
    "Hausgeräte": ("DE", ("appliance",), "https://www.hausgeraete-test.de/rss/news"),
    "RappelConso": ("FR", (), "https://rappel.conso.gouv.fr/rss"),
    "CPSC": (
        "US",
        ("appliance", "electronics", "other"),
        "https://www.cpsc.gov/Newsroom/CPSC-RSS-Feed/Recalls-RSS",
    ),
    "FDA": (
        "US",
        ("food", "medical", "cosmetics"),
        "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/recalls/rss.xml",
    ),
    "OPSS": ("GB", (), "https://www.gov.uk/product-safety-alerts-reports-recalls.atom"),
}


def sources(profile):
    region = profile["market"]
    selected = [
        name
        for name, (market, sectors, _) in FEEDS.items()
        if (market == region or (market == "EU" and region in strategy.EU))
        and (not sectors or profile["sector"] in sectors)
    ]
    if region in strategy.EU and profile["sector"] == "appliance":
        selected.insert(0, "APPLiA")
    return selected


def clean_url(raw):
    parts = urlsplit(raw)
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username:
        return None
    query = urlencode(
        [
            (k, v)
            for k, v in parse_qsl(parts.query)
            if not k.startswith("utm_") and k not in {"fbclid", "gclid"}
        ]
    )
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def fetch_feed(name):
    url = FEEDS[name][2]
    with httpx.stream("GET", url, timeout=16, follow_redirects=False) as response:
        response.raise_for_status()
        raw = bytearray()
        for part in response.iter_bytes():
            raw.extend(part)
            if len(raw) > 5000000:
                raise ValueError("订阅内容过大")
    feed = feedparser.parse(bytes(raw))
    entries = []
    for row in feed.entries:
        link = clean_url(row.get("link", ""))
        date = row.get("published_parsed") or row.get("updated_parsed")
        if not date and name == "CPSC":
            try:
                date = datetime.strptime(row.get("published", ""), "%B %d, %Y").timetuple()
            except ValueError:
                continue
        if not link or not date or not row.get("title"):
            continue
        entries.append(
            dict(
                title=row.title[:400],
                url=link,
                published_at=datetime(*date[:6], tzinfo=timezone.utc).isoformat(),
                summary=BeautifulSoup(row.get("summary", ""), "html.parser").get_text(
                    " ", strip=True
                )[:1500],
            )
        )
    if not entries:
        raise ValueError("未找到含日期和链接的条目")
    return entries


def search_rss(entries, terms):
    try:
        from mcp_server.tools.data_query import DataQueryTools
        from trendradar.storage.base import RSSData, RSSItem
        from trendradar.storage.local import LocalStorageBackend
    except ImportError:
        return "内置 RSS 匹配（TrendRadar 未安装）", entries
    # Separate roots and feed IDs prevent concurrent projects sharing the tool's query cache.
    with TemporaryDirectory() as root:
        now = datetime.now()
        feed = Path(root).name
        clock = now.strftime("%H:%M")
        data = RSSData(
            date=now.date().isoformat(),
            crawl_time=clock,
            items={
                feed: [
                    RSSItem(feed_id=feed, feed_name=feed, crawl_time=clock, **row)
                    for row in entries
                ]
            },
            id_to_name={feed: feed},
        )
        storage = LocalStorageBackend(
            str(Path(root) / "output"), enable_txt=False, enable_html=False
        )
        try:
            if not storage.save_rss_data(data):
                raise ValueError("RSS 入库失败")
        finally:
            storage.cleanup()
        tool = DataQueryTools(project_root=root)
        urls = set()
        for term in terms:
            result = tool.search_rss(
                keyword=term, feeds=[feed], days=1, limit=100, include_summary=True
            )
            if not result.get("success"):
                raise ValueError("TrendRadar search_rss 失败")
            urls.update(row["url"] for row in result["data"])
        return "TrendRadar search_rss", [r for r in entries if r["url"] in urls]


def hits(text, terms):
    return [t for t in terms if t.casefold() in text.casefold()]


def collect_feed(aid, profile, name):
    terms = strategy.unique(profile["keywords"] + profile["local_terms"])
    risk = profile["risk_terms"]
    market, _, url = FEEDS[name]

    def load():
        entries = fetch_feed(name)
        engine, rows = search_rss(entries, strategy.unique(terms + risk))
        items = []
        for r in rows:
            text = r["title"] + " " + r["summary"]
            matched = hits(text, terms)
            if not matched:
                continue
            items.append(
                dict(
                    source=name,
                    title=r["title"],
                    original_url=r["url"],
                    published=r["published_at"],
                    excerpt=r["summary"],
                    matched_queries=matched,
                    risk_hits=hits(text, risk),
                    market_basis=market + " 订阅，适用地区待核实",
                    evidence_status="待核实舆情",
                    unverified=True,
                )
            )
        return dict(engine=engine, scanned=len(entries), keyword_hits=len(rows)), items

    return batches.collect(
        aid, name, dict(feed_url=url, market=market, terms=terms, risk_terms=risk), load
    )


def collect(aid, profile):
    names = [name for name in sources(profile) if name in FEEDS]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(names, pool.map(lambda name: collect_feed(aid, profile, name), names)))


def deduplicate(records):
    merged = []
    seen = {}
    for r in records:
        url = clean_url(r["original_url"]) if r.get("original_url") else None
        # Keep distinct official notices even if they link to the same supporting file.
        if r.get("document_symbol"):
            merged.append(r)
            continue
        title = re.sub(r"[^\w]+", "", r["title"].casefold())
        keys = [("url", url)] if url else []
        if len(title) >= 15:
            keys.append(("headline", title, r["published"][:10]))
        prior = next((seen[k] for k in keys if k in seen), None)
        if prior is not None:
            prior.setdefault("mentions", []).append(r)
        else:
            merged.append(r)
        for k in keys:
            seen[k] = prior if prior is not None else r
    return merged
