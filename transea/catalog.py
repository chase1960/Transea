"""Company and product profiles used by every platform workflow."""
from engineering.domain import load_fixture

AIR = load_fixture()
COMPANIES = {
    "hearth": {
        "id": "hearth", "name": "Hearth 小家电", "type": "C", "product": "空气炸锅",
        "sku": "AF-50-DEMO", "description": "5 L 台面式空气炸锅，面向海外零售消费者。",
        "facts": ["5 L 容量", "1500 W", "120 V / 60 Hz", "可拆篮筐", "28 × 32 cm 占地"],
        "markets": ["US", "DE", "GB"]
    },
    "sweep": {
        "id": "sweep", "name": "Horizon 工业设备", "type": "B", "product": "大型扫地机器车",
        "sku": "SW-PRO-DEMO", "description": "面向园区、物业和仓储运营商的清洁设备。",
        "facts": ["户外作业", "面向园区与物业运营", "供货规格和资质待企业确认"],
        "markets": ["US", "DE", "GB"]
    },
}
MARKETS = {row["id"]: row for row in AIR["markets"]}

CAMPAIGNS = {
    "solo": {"name": "独居生活", "headline": "Make room for dinner.",
             "body": "5 L capacity in a 28 × 32 cm countertop footprint.",
             "angle": "用占地和可拆篮筐解释租房厨房的使用体验。",
             "shots": ["展示台面尺寸", "镜头切到可拆篮筐", "展示 5 L 规格"]},
    "family": {"name": "多人使用", "headline": "A little more room for dinner.",
               "body": "Explore the 5 L removable basket before choosing what fits your routine.",
               "angle": "先展示篮筐可用空间，再交给家庭判断是否适合。",
               "shots": ["用俯拍展示篮筐", "分镜展示多人分餐", "标注容量与产品尺寸"]},
    "shop": {"name": "专业美食店", "headline": "Test the fit for your menu.",
             "body": "Review the basket size and electrical specifications before a trial.",
             "angle": "先核对菜单批量、试机要求及商用适用性。",
             "shots": ["呈现样品试机", "展示规格表", "邀请预约试用"]},
}
