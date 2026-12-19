"""Replay-only signal feed. Original evidence is kept apart from rule references."""

from decimal import Decimal
from .catalog import classify

FEED = [
    ("policy", "A", "policy", "模拟主管部门", "包装采购材料新限制", "A"),
    ("proposal", "B", "proposal", "模拟行业协会", "行业提出加征关税建议", "D"),
    ("news1", "B", "proposal", "模拟媒体甲", "转述协会加税建议", "D"),
    ("news2", "B", "proposal", "模拟媒体乙", "报道协会建议", "D"),
    ("forum", "B", "proposal", "模拟论坛", "转载媒体甲报道", "D"),
    ("social", "B", "proposal", "模拟社媒", "转发协会消息", "D"),
    ("deadline", "C", "deadline", "模拟主管部门", "包装过渡期倒计时", "A"),
]


def signals():
    return [
        dict(id=i, event=e, root_source=root, source=s, title=t, evidence_grade=g, mode="模拟")
        for i, e, root, s, t, g in FEED
    ]


def evaluate_event(request, product, tasks):
    scenario = request.event
    matched = product.destination == "DE"
    records = [r for r in signals() if r["event"] == scenario]
    result = {
        "scenario": scenario,
        "mode": "模拟",
        "records": records,
        "independent_sources": len({r["root_source"] for r in records}),
        "matched": matched,
        "upgrade": False,
        "deadline_day": None,
        "rule_ids": ["TARIFF_SCENARIO"] if scenario == "B" else ["PACK"],
    }
    if scenario == "B":
        candidate = classify(product)["recommendation"]
        matched = bool(matched and candidate and candidate["hs"].startswith("8516"))
        amount = (
            Decimal(str(request.customs_value_eur)) * Decimal(str(request.extra_rate_points)) / 100
        )
        return dict(
            result,
            matched=matched,
            incremental_eur_per_unit=str(amount.quantize(Decimal("0.01"))) if matched else None,
            evidence_grade="D",
            impact="潜在成本上升" if matched else "市场未命中",
            reason="行业提议；模拟税率仅用于情景测算",
        )
    pack = next((t for t in tasks if t["id"] == "pack" and "PACK" in t["rule_ids"]), None)
    matched = bool(matched and pack and request.affected_batch and not request.transition_exempt)
    if not matched:
        return dict(
            result,
            matched=False,
            evidence_grade="A",
            impact="未命中",
            reason="目的地、包装任务、批次或过渡条件未命中",
        )
    crosses = request.purchase_in_days + request.stock_days >= request.remaining_days
    limit = min(request.remaining_days, request.purchase_in_days)
    prep = (
        pack["days"]
        + sum(t["days"] for t in tasks if t["id"] in pack["depends_on"])
        + request.procurement_buffer_days
    )
    # A prompts review before the next purchase. C escalates at the latest start.
    urgent = crosses and (limit <= prep or (scenario == "A" and limit < product.launch_period_days))
    return dict(
        result,
        upgrade=urgent,
        deadline_day=limit if urgent else None,
        evidence_grade="A",
        impact="采购前置核验" if urgent else "跟踪",
        reason=f"生效剩余 {request.remaining_days} 天，采购距今 {request.purchase_in_days} 天，准备需 {prep} 天；"
        + ("本批库存跨越生效日，需前置包装核验。" if urgent else "尚未触发紧急调整。"),
    )
