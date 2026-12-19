"""Render the one-page architecture figure with a locally installed Chinese font."""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REGULAR = os.getenv("TRANSEA_FIGURE_FONT", "C:/Windows/Fonts/msyh.ttc")
BOLD = os.getenv("TRANSEA_FIGURE_BOLD_FONT", "C:/Windows/Fonts/msyhbd.ttc")

image = Image.new("RGB", (1800, 1050), "#f2f5fb")
draw = ImageDraw.Draw(image)
ink, blue, dim = "#152039", "#2c5deb", "#52637f"


def text(pos, label, size, color=ink, bold=False):
    draw.text(pos, label, font=ImageFont.truetype(BOLD if bold else REGULAR, size), fill=color)


def card(box, fill="#ffffff", line="#dce5f7", radius=24):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=line, width=2)


def arrow(x1, y1, x2, y2):
    draw.line((x1, y1, x2, y2), fill="#7895ef", width=4)
    if x1 == x2:
        draw.polygon(((x2, y2), (x2-8, y2-14), (x2+8, y2-14)), fill="#7895ef")
    else:
        draw.polygon(((x2, y2), (x2-14, y2-8), (x2-14, y2+8)), fill="#7895ef")


card((50, 38, 1750, 232), "#131f48", "#131f48", 32)
text((84, 63), "Transea", 53, "#ffffff", True)
text((319, 77), "AI 出海增长平台", 42, "#ffffff", True)
text((87, 156), "从市场预演到销售跟进与协同交付", 28, "#c7d7ff")
text((1270, 88), "统一企业与产品档案", 25, "#e1eaff", True)
text((1270, 134), "工业设备 B 端  /  小家电 C 端", 23, "#b9ccff")

stages = [
    ("01", "市场预演", "当地消费者画像", "购买与询价组合", "三级合规与市场情绪"),
    ("02", "行动方案", "B 端公开潜客筛选", "C 端三类营销场景", "图片和短视频确认"),
    ("03", "客户跟进", "多轮对话需求卡", "高意向交给销售", "轻度、重度流失运营"),
    ("04", "执行追踪", "一句话生成出海单", "节点工时与滚动基准", "责任人自动催办"),
]
for i, (index, name, first, second, third) in enumerate(stages):
    x = 50 + i * 433
    card((x, 271, x + 400, 496))
    text((x+23, 290), index, 30, blue, True)
    text((x+85, 287), name, 33, ink, True)
    for n, label in enumerate((first, second, third)):
        draw.ellipse((x+28, 359+n*40, x+36, 367+n*40), fill=blue)
        text((x+51, 343+n*40), label, 25, dim)
    if i < 3:
        arrow(x+403, 383, x+431, 383)
    arrow(x+200, 499, x+200, 539)

card((50, 544, 1750, 658), "#e4edff", "#cbd9fb")
text((83, 566), "FastAPI 业务编排", 31, "#173caa", True)
text((83, 612), "任务隔离和结果回写    /    授权草案与执行回执    /    SQLite 任务、客户、流程和催办记录", 23, "#254d9f")
text((1443, 579), "本地单用户运行", 21, "#254d9f")

engines = [
    ("历次访谈和新增模拟", "Microsoft TinyTroupe", "虚拟人物访谈、报价测试、TF-IDF 特征"),
    ("政策与信源", "hegui 合规引擎", "联网核验、风险证据、整改版本"),
    ("排程与供应响应", "gongyinglian / frePPLe", "工序、采购延误、成本与救单草案"),
    ("可配置外部服务", "搜索、消息、媒体", "Brave Search、渠道网关、Pillow / FFmpeg"),
]
for i, (role, name, detail) in enumerate(engines):
    x = 50 + i * 433
    arrow(x+200, 661, x+200, 697)
    card((x, 703, x+400, 873))
    text((x+22, 720), role, 20, blue, True)
    text((x+22, 753), name, 26, ink, True)
    text((x+22, 811), detail, 18, dim)
card((50, 913, 1750, 995), "#18264e", "#18264e", 22)
text((82, 937), "执行反馈", 25, "#ffffff", True)
text((231, 937), "节点历史 → 工时阈值 → 定时扫描 → 负责人收件箱 → 更新进度与完成记录", 25, "#dce7ff")
image.save(HERE / "architecture.png", optimize=True)
