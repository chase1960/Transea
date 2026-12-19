"""Transparent scenario arithmetic; no generated demand or compliance scores."""
from copy import deepcopy
import json
from math import ceil
from pathlib import Path
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]


def load_fixture():
    return json.loads((ROOT / "data/air_fryer.json").read_text(encoding="utf-8"))


class Scenario(BaseModel):
    market: str = Field(default="US", pattern="^(US|DE|GB)$")
    capacity_l: float = Field(default=5, ge=3, le=8)
    price: float = Field(default=69.99, gt=0, le=1000)
    quantity: int = Field(default=500, ge=1, le=100000)
    voltage: int = Field(default=120, ge=100, le=250)
    frequency_hz: int = Field(default=60, ge=50, le=60)
    plug: str = Field(default="US", pattern="^(US|EU|UK)$")
    factory_usd: float = Field(default=21, gt=0, le=1000)
    freight_usd: float = Field(default=8, ge=0, le=1000)
    fixed_usd: float = Field(default=3500, ge=0, le=1000000)


def evaluate(s: Scenario):
    fixture = load_fixture()
    market = next(m for m in fixture["markets"] if m["id"] == s.market)
    costs = fixture["costs"]
    delta = s.capacity_l - 5
    factory = s.factory_usd + delta * 1.8
    packaging = max(0.5, costs["packaging_usd"] + delta * 0.25)
    freight = max(0, s.freight_usd + delta * 0.6)
    gross_usd = s.price * market["usd_per_currency"]
    channel = gross_usd * costs["channel_rate"]
    returns = gross_usd * costs["returns_rate"]
    tax_reserve = gross_usd * costs["tax_duty_reserve_rate"]
    landed = factory + packaging + freight + tax_reserve
    variable = landed + channel + returns
    contribution = gross_usd - variable
    electrical_mismatch = (s.voltage, s.frequency_hz, s.plug) != (market["voltage"], market["frequency_hz"], market["plug"])
    size_change = s.capacity_l != 5
    changes = []
    if size_change:
        changes.append({"item": "容量变更", "action": "复核篮筐、发热系统、外壳、包装与装箱；重新取得报价和测试。", "cost_usd": round(delta * (1.8 + .25 + .6), 2), "days": 7})
    if electrical_mismatch:
        changes.append({"item": "电气版本不匹配", "action": f"目标演示版本为 {market['voltage']} V / {market['frequency_hz']} Hz / {market['plug']} 插头；确认设计变更与重新测试。", "cost_usd": None, "days": 12})
    risks = [
        {"id": "electrical", "title": "电气版本核对", "status": "blocked" if electrical_mismatch else "review", "evidence": f"当前 {s.voltage} V / {s.frequency_hz} Hz / {s.plug}；目标版本 {market['voltage']} V / {market['frequency_hz']} Hz / {market['plug']}。匹配只代表演示配置一致。", "source": "企业需确认的目标电气版本（演示假设）", "url": None, "owner": "产品工程", "action": "确认电气图纸、插头、电源线、铭牌及目标市场测试；配置一致不代表获得准入。"},
        {"id": "safety", "title": "目标市场安全与准入资料", "status": "missing", "evidence": "未提供任何测试报告、技术文件、适用规则清单或责任主体资料。", "source": "欧盟官方 CE 概览（德国）" if s.market == "DE" else "GOV.UK 产品安全指引" if s.market == "GB" else "CPSC 企业安全指引", "url": "https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/index_en.htm" if s.market == "DE" else "https://www.gov.uk/guidance/product-safety-for-businesses-a-to-z-of-industry-guidance" if s.market == "GB" else "https://www.cpsc.gov/Business--Manufacturing", "owner": "合规负责人", "action": "由专业人员确定适用要求，核验文件覆盖型号及有效版本。此处是待复核清单，不是法规自动判定。"},
        {"id": "claims", "title": "原文健康宣传缺少证据", "status": "missing", "evidence": fixture["product"]["original_copy"], "source": "演示产品原文与缺失的佐证材料", "url": None, "owner": "品牌与合规", "action": "两版英文示例均删除健康承诺；性能、节能、洗碗机适用与涂层声明均需单独证据。"},
        {"id": "materials", "title": "食品接触材料、说明书与追溯", "status": "missing", "evidence": "缺少篮筐涂层、接触材料、说明书、警示、批次与进口商资料。", "source": "企业资料缺口；适用要求待目标市场复核", "url": None, "owner": "质量与供应商", "action": "取得材质与测试资料，确认语言和追溯要求；禁止根据供应商口头承诺标记通过。"},
    ]
    if s.quantity < costs["moq"]:
        risks.append({"id": "moq", "title": "订单量低于演示 MOQ", "status": "blocked", "evidence": f"订单 {s.quantity}，假设 MOQ {costs['moq']}", "source": "供应链演示假设，待询价", "url": None, "owner": "采购", "action": "重谈 MOQ 或调整首批数量。"})
    if contribution <= 0:
        risks.append({"id": "margin", "title": "单件贡献毛利非正", "status": "blocked", "evidence": f"贡献毛利 USD {contribution:.2f}", "source": "当前成本情景", "url": None, "owner": "财务", "action": "重新定价或降本；无法计算正向盈亏平衡销量。"})
    scenarios = []
    for label, price_factor, freight_factor in [("保守", .9, 1.2), ("基准", 1, 1), ("乐观", 1.1, .9)]:
        revenue = gross_usd * price_factor
        margin = revenue * (1 - costs["channel_rate"] - costs["returns_rate"] - costs["tax_duty_reserve_rate"]) - factory - packaging - freight * freight_factor
        scenarios.append({"label": label, "contribution_usd": round(margin, 2), "price_factor": price_factor, "freight_factor": freight_factor})
    return {"scenario": s.model_dump(), "market": market, "assumption": fixture["cost_note"], "economics": {"gross_revenue_usd": round(gross_usd, 2), "factory_usd": round(factory, 2), "packaging_usd": round(packaging, 2), "freight_usd": round(freight, 2), "channel_usd": round(channel, 2), "returns_usd": round(returns, 2), "tax_reserve_usd": round(tax_reserve, 2), "variable_cost_usd": round(variable, 2), "contribution_usd": round(contribution, 2), "break_even_units": ceil(s.fixed_usd / contribution) if contribution > 0 else None, "batch_profit_usd": round(contribution * s.quantity - s.fixed_usd, 2), "upfront_cash_usd": round(s.fixed_usd + landed * s.quantity, 2), "cash_note": "估算首批固定投入+产品包装物流税费；不含渠道账期等资金缺口。", "lead_days": costs["production_days"] + costs["shipping_days"] + sum(c["days"] for c in changes)}, "sensitivity": scenarios, "changes": changes, "risks": risks, "readiness": "暂缓试销：补齐证据、真实报价与真人验证", "human_validation": {"count": 0, "status": "not_started"}}
