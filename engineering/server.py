"""Local-only API and UI for the export prototype."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import threading
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from engineering.domain import ROOT, Scenario, evaluate, load_fixture

app = FastAPI(title="空气炸锅出海研究工作台", version="0.1.0")
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
job = None
job_lock = threading.Lock()


def read_json(path, fallback=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def simulation():
    pointer = read_json(ROOT / "outputs/latest.json")
    if pointer:
        path = ROOT / "outputs" / pointer["run"] / "results.json"
        return read_json(path)
    attempts = sorted((ROOT / "outputs").glob("*/results.json")) if (ROOT / "outputs").exists() else []
    if attempts:
        return read_json(attempts[-1])
    return {"metadata": {"status": "not_run", "market": "US", "real_human_responses": 0}, "interview": [], "concept_test": [], "errors": []}


@app.get("/")
def index():
    return FileResponse(ROOT / "web/index.html")


@app.get("/api/workspace")
def workspace():
    return {"fixture": load_fixture(), "trade": read_json(ROOT / "data/trade.json", {"records": [], "scope_warning": "贸易数据尚未抓取"}), "simulation": simulation(), "document": read_json(ROOT / "outputs/documents/latest.json"), "repositories": read_json(ROOT / "repositories.lock.json", []), "model_diagnostic": read_json(ROOT / "outputs/api-diagnostic.json")}


@app.post("/api/evaluate")
def evaluate_scenario(scenario: Scenario):
    return evaluate(scenario)


@app.get("/api/job")
def job_status():
    with job_lock:
        if job is None:
            return {"status": "idle"}
        code = job["process"].poll()
        log = job["log_path"].read_text(encoding="utf-8", errors="replace") if job["log_path"].exists() else ""
        return {"status": "running" if code is None else "complete" if code == 0 else "failed", "kind": job["kind"], "exit_code": code, "log": log[-4000:]}


@app.post("/api/jobs/{kind}")
def run_job(kind: str):
    global job
    if kind not in ("simulate", "trade"):
        raise HTTPException(404, "Unknown job")
    with job_lock:
        if job is not None and job["process"].poll() is None:
            raise HTTPException(409, "已有任务在运行")
        logs = ROOT / "outputs/jobs"
        logs.mkdir(parents=True, exist_ok=True)
        path = logs / f"{uuid.uuid4().hex}.log"
        args = [sys.executable, "-u", "-m", f"engineering.{kind}"]
        import os
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        with path.open("w", encoding="utf-8") as stream:
            process = subprocess.Popen(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        job = {"process": process, "kind": kind, "log_path": path}
        return {"status": "started", "kind": kind}


@app.post("/api/documents")
async def upload_document(request: Request):
    # Only local Markdown is accepted. Names/paths are never taken from clients.
    chunks = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > 2_000_000:
            raise HTTPException(413, "演示仅支持 2 MB 以内 Markdown")
        chunks.append(chunk)
    try:
        text = b"".join(chunks).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "请上传 UTF-8 Markdown")
    folder = ROOT / "outputs/uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.md"
    path.write_text(text, encoding="utf-8")
    from engineering.ingest import ingest
    try:
        return await __import__("asyncio").to_thread(ingest, path)
    except Exception as exc:
        raise HTTPException(422, f"Docling 解析失败：{type(exc).__name__}")


@app.get("/api/survey")
def survey():
    payload = {"status": "draft_not_published", "market": "US", "real_responses": 0, "recruitment": "招募美国目标人群；随机展示顺序，固定价格、产品与规格。未连接 Formbricks 实例。", "concepts": load_fixture()["concepts"], "questions": ["Which version is easier to understand: A, B, or neither? Why?", "What information is missing?", "Would you consider purchasing this product at USD 69.99? Yes / Maybe / No. Why?", "Which appliances do you currently use for these meals?"]}
    return PlainTextResponse(json.dumps(payload, ensure_ascii=False, indent=2), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="human-survey-draft.json"'})


@app.post("/api/report")
def report(scenario: Scenario):
    v = evaluate(scenario)
    e = v["economics"]
    sim = simulation()
    lines = ["# 空气炸锅外贸试销决策单", "", f"生成时间：{datetime.now(timezone.utc).isoformat()}", f"目标候选市场：{v['market']['name']}；渠道尚未由企业确认。", "", "**当前结论：暂缓试销。** 完成适用要求复核、真实报价与目标市场真人验证后再决策。", "", "## 产品与成本情景", f"- 容量：{scenario.capacity_l} L；电气版本：{scenario.voltage} V / {scenario.frequency_hz} Hz / {scenario.plug}", f"- 售价：{scenario.price} {v['market']['currency']}；数量：{scenario.quantity}", f"- 单件贡献毛利：USD {e['contribution_usd']}；盈亏平衡销量：{e['break_even_units'] if e['break_even_units'] is not None else '不可计算（毛利非正）'}", f"- 首批利润：USD {e['batch_profit_usd']}；首批现金估算：USD {e['upfront_cash_usd']}", f"- 交期估算：{e['lead_days']} 天。", "", v["assumption"], "", "## 模拟与真人反馈", f"- 已保存的美国模拟状态：{sim['metadata']['status']}；访谈 {len(sim['interview'])}，概念反馈 {len(sim['concept_test'])}。", "- 已保存模拟仅适用于其原始 5 L、USD 69.99 美国输入；当前情景若有改变，须另行模拟。", "- 真人反馈：0；未作购买率或市场份额推断。", "", "## 待完成事项"]
    for risk in v["risks"]:
        lines += [f"- [{risk['status']}] {risk['title']}（{risk['owner']}）：{risk['action']} 依据：{risk['source']}" + (f" {risk['url']}" if risk["url"] else "")]
    lines += ["", "## 市场数据边界", load_fixture()["product"]["hs_note"], "可查 data/trade.json 的完整来源、查询参数和缺失信息。", "", "## 下一步", "确认主营渠道与产品版本；由报关与合规人员确认分类和适用要求；取得供应商报价；用同价同规格 A/B 招募真人，再单独测试价格和容量。"]
    return PlainTextResponse("\n".join(lines), headers={"Content-Disposition": 'attachment; filename="air-fryer-export-decision.md"'})
