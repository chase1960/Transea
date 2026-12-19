"""Commodity classification only. HS candidates are not legal authorities."""

import pyhscodes

from .models import Product

# Each row is a candidate commodity description. Multiple products can share a code.
GOODS = (
    ("电热水壶", "电热水壶 电水壶 electric kettle", "851679", "85167970"),
    ("不锈钢炉用水壶", "普通水壶 炉用水壶 stovetop kettle", "732393", "73239300"),
    ("电咖啡机", "电咖啡机 咖啡机 coffee maker", "851671", "85167100"),
    ("电茶壶", "电茶壶 煮茶器 tea maker", "851671", "85167100"),
    ("电饭煲", "电饭煲 电饭锅 rice cooker", "851660", "85166090"),
    ("面包烘烤器", "烤面包机 多士炉 toaster", "851672", "85167200"),
    ("电熨斗", "电熨斗 electric iron", "851640", "85164000"),
    ("电吹风", "电吹风 吹风机 hair dryer", "851631", "85163100"),
    ("微波炉", "微波炉 microwave", "851650", "85165000"),
    ("电热水器", "电热水器 储水式热水器 water heater", "851610", "85161080"),
    ("电磁炉", "电磁炉 induction hob", "851660", "85166050"),
    ("其他家用电热器具", "家用电热器具 heating appliance", "851679", "85167970"),
)
VERSION = "demo-2026-12"


def _local_candidates(p: Product):
    text = " ".join([p.product_name, p.function or "", p.structure or ""]).lower()
    ranked = []
    for label, aliases, hs, cn in GOODS:
        words = aliases.split()
        terms = [
            label,
            *(w for w in words if not w.isascii()),
            " ".join(w for w in words if w.isascii()),
        ]
        hits = [term for term in terms if term and term.lower() in text]
        score = max(map(len, hits), default=0)
        ranked.append((score, label, hs, cn))
    ranked.sort(key=lambda row: -row[0])
    score, label, hs, cn = ranked[0]
    conflict = (p.electric is False and hs.startswith("85")) or (
        hs == "732393" and (p.power or p.voltage)
    )
    if hs == "732393" and not any(
        m in " ".join([text, *p.materials]).lower() for m in ("不锈钢", "stainless")
    ):
        conflict = True
    certain = score >= 3 and score > ranked[1][0] and not conflict and label != "其他家用电热器具"

    def candidate(row):
        return {
            "description": row[1],
            "hs": row[2],
            "cn": row[3] if p.destination == "DE" else None,
        }

    return {
        "source": "本地模拟商品编码库",
        "version": VERSION,
        "recommendation": candidate(ranked[0]) if certain else None,
        "alternatives": (
            [candidate(row) for row in ranked[1:3]]
            if certain
            else [candidate(row) for row in ranked[:3] if row[0]]
        ),
        "confidence": "演示词条匹配" if certain else "低",
        "manual_review": not certain,
        "reason": (
            f"名称或用途匹配“{label}”，申报前需复核归类注释。"
            if certain
            else "名称、用途或结构不足以区分候选，需人工归类。"
        ),
        "needed": [] if certain else ["主要功能及加热方式", "材料与结构", "产品规格书"],
    }


def classify(p: Product):
    if p.hs_code is None:
        result = _local_candidates(p)
        candidate = result["recommendation"]
        code = candidate["hs"] if candidate else None
    else:
        code = p.hs_code
        result = dict(
            source="上游提供的 HS 候选码",
            version=None,
            recommendation=None,
            alternatives=[],
            confidence="候选归类待核实",
            manual_review=True,
            reason="需核对所报编码与实物的归类关系。",
            needed=["归类依据或规格书"],
        )

    lookup = dict(
        provider="pyhscodes",
        package_version=pyhscodes.__version__,
        hs=code,
        status="no_candidate",
        standards=[],
        cbam=None,
    )
    result["hs_lookup"] = lookup
    result["regulatory_queries"] = []
    if code is None:
        return result
    entry = pyhscodes.hscodes.get(hscode=code)
    if entry is None:
        lookup["status"] = "not_found"
        result.update(
            recommendation=None,
            manual_review=True,
            confidence="低",
            reason=f"pyhscodes 未收录候选码 {code}，需要重新归类。",
            needed=["六位 HS 编码及归类依据"],
        )
        return result

    lookup.update(
        status="found",
        description=entry.description,
        parent=entry.parent,
        standards=list(entry.standards),
        cbam=entry.CBAM,
    )
    if p.hs_code is not None:
        result["recommendation"] = dict(hs=code, description=entry.description, cn=None)
    return result
