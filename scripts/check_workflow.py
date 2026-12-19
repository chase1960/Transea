"""Verify the main Transea journeys in an isolated local browser session."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_port(number, process):
    for _ in range(80):
        if process.poll() is not None:
            raise RuntimeError(f"Local service exited before opening port {number}")
        try:
            with socket.create_connection(("127.0.0.1", number), timeout=0.2):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"Local service did not open port {number}")


def save_stage(page, fields, action):
    form = page.locator("#order-evidence")
    expect(form).to_be_visible()
    for name, value in fields.items():
        form.locator(f'[name="{name}"]').fill(value)
    form.get_by_role("button", name=action, exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("凭证已归档")
    page.get_by_role("button", name="完成节点", exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("节点已完成")


def tracked_order(browser, base, database):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/#crm")
    page.get_by_label("客户", exact=True).fill("验收客户 Grace")
    page.get_by_label("销售负责人", exact=True).fill("林晓")
    page.get_by_label("对话记录", exact=True).fill("销售：We can send a quotation.\n客户：I am ready to order 500 units.")
    page.get_by_role("button", name="保存并提取需求").click()
    expect(page.get_by_role("heading", name="验收客户 Grace")).to_be_visible()
    page.get_by_role("button", name="创建关联出海单").click()
    expect(page.locator("#order select[name=contact_id] option:checked")).to_have_text("验收客户 Grace · 林晓")
    page.get_by_label("出海需求").fill("向美国出货 500 台")
    page.get_by_role("button", name="预览出海单").click()
    expect(page.get_by_role("dialog")).to_contain_text("验收客户 Grace")
    page.get_by_role("button", name="确认创建出海单").click()
    expect(page.get_by_role("heading", name="追踪执行效果")).to_be_visible()
    expect(page.get_by_text("查看客户需求快照 · 验收客户 Grace")).to_be_visible()
    order_id = page.url.rsplit("order=", 1)[-1]
    order_api = base + "/api/hearth/orders/" + order_id
    order = page.request.get(order_api).json()

    # Move only the throwaway node past its SLA to exercise the actual reminder scheduler.
    from transea.workflow import scan
    previous = os.environ.get("TRANSEA_PLATFORM_DB")
    os.environ["TRANSEA_PLATFORM_DB"] = str(database)
    try:
        with closing(sqlite3.connect(database)) as conn, conn:
            conn.execute("UPDATE nodes SET started=? WHERE project=? AND stage='discovery'",
                         (time.time() - 40 * 3600, order["project_id"]))
        assert scan() == 1
    finally:
        if previous is None:
            del os.environ["TRANSEA_PLATFORM_DB"]
        else:
            os.environ["TRANSEA_PLATFORM_DB"] = previous

    page.reload()
    expect(page.get_by_text("卡点", exact=True)).to_be_visible()
    page.get_by_role("button", name="标记已读").click()
    expect(page.get_by_text("已读", exact=False).filter(has_not_text="标记已读")).to_be_visible()
    page.get_by_role("button", name="暂停计时", exact=True).click()
    page.get_by_label("外部等待原因").fill("等待客户寄出样品")
    page.get_by_role("button", name="确认暂停计时").click()
    expect(page.get_by_text("外部等待", exact=True)).to_be_visible()
    expect(page.get_by_text("等待客户寄出样品", exact=True)).to_be_visible()
    page.get_by_role("button", name="恢复计时").click()
    page.get_by_role("button", name="完成节点", exact=True).click()

    expect(page.get_by_role("link", name="先归档凭证")).to_be_visible()
    page.get_by_role("link", name="先归档凭证").click()
    expect(page.locator("#order-evidence input[name=actor]")).to_be_focused()
    assert page.url.endswith(order_id)
    expect(page.get_by_role("button", name="完成节点", exact=True)).to_have_count(0)
    save_stage(page, {"clearance_ref":"COM-QA-001", "notes":"验收环境模拟合规负责人复核"}, "保存合规放行凭证")
    save_stage(page, {"confirmation_ref":"CRM-QA-001", "notes":"验收环境模拟客户接受报价"}, "保存销售确认凭证")
    page.get_by_role("button", name="从排程服务读取凭证").click()
    page.get_by_role("button", name="确认执行").click()
    expect(page.get_by_role("status")).to_contain_text("尚未配置出海单排程读取服务")
    save_stage(page, {"plan_ref":"ERP-QA-001", "source_system":"验收 ERP", "expected_ship_on":"2027-04-01"}, "保存采购排程凭证")
    save_stage(page, {"delivery_ref":"POD-QA-001", "delivered_at":"2025-04-01T09:00",
                      "notes":"验收环境模拟签收"}, "保存交付签收凭证")
    expect(page.get_by_text("已交付", exact=True)).to_be_visible()
    page.get_by_text("记录业务反馈", exact=True).click()
    page.locator("#order-feedback [name=kind]").select_option("converted")
    page.get_by_label("业务凭证或客户原话").fill("验收环境模拟签收后成交记录 CRM-QA-001")
    page.get_by_role("button", name="保存业务反馈").click()
    expect(page.get_by_role("status")).to_contain_text("业务反馈已保存")
    audit = page.request.get(base + "/api/hearth/feedback/events?market=US").json()
    assert any(row["kind"] == "converted" and row["order_id"] == order_id for row in audit)
    order = page.request.get(order_api).json()
    assert order["status"] == "delivered" and len(order["milestones"]) == 4
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not errors, errors
    page.close()


def desktop_paths(browser, base):
    page = browser.new_page(viewport={"width": 1440, "height": 1024}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/api/hearth/research/jobs?*", lambda route: route.fulfill(
        json=[{"id":"offline-ui-check","status":"running"}]))
    page.route("**/api/hearth/research/jobs/offline-ui-check/status", lambda route: route.fulfill(
        json={"id":"offline-ui-check","status":"complete"}))
    page.goto(base + "/#market")
    expect(page.get_by_role("heading", name="当地消费者画像")).to_be_visible()
    expect(page.get_by_role("heading", name="Alex")).to_be_visible()
    page.get_by_label("信号摘要").fill("输入过程中预演完成")
    expect(page.get_by_role("button", name="查看最新预演结果")).to_be_visible(timeout=10000)
    expect(page.get_by_label("信号摘要")).to_have_value("输入过程中预演完成")
    page.unroute("**/api/hearth/research/jobs?*")
    page.unroute("**/api/hearth/research/jobs/offline-ui-check/status")
    page.get_by_role("link", name="行动方案").click()
    page.get_by_role("button", name="多人使用").click()
    expect(page.get_by_text("A little more room for dinner.")).to_be_visible()
    page.get_by_role("button", name="生成宣传图").click()
    page.get_by_role("dialog").get_by_role("button", name="不了").click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    def lose_confirmation_reply(route):
        if route.request.method != "POST":
            route.continue_()
            return
        response = route.fetch()
        assert response.status == 202
        route.abort()

    page.route("**/api/hearth/approvals/*", lose_confirmation_reply)
    page.get_by_role("button", name="生成宣传图").click()
    page.get_by_role("button", name="好的，请帮我生成图片").click()
    expect(page.get_by_role("status")).to_contain_text("操作回执暂未收到")
    page.unroute("**/api/hearth/approvals/*")
    with page.expect_download() as download:
        page.get_by_role("button", name="生成宣传图").click()
    assert download.value.suggested_filename.endswith(".png")
    history = page.request.get(base+"/api/hearth/approvals").json()
    assert sum(item["kind"]=="image" for item in history) == 1
    page.reload()
    page.get_by_text("最近操作",exact=True).click()
    page.get_by_role("button",name="查看状态",exact=True).first.click()
    expect(page.get_by_role("link",name="下载素材")).to_be_visible()

    page.get_by_role("link", name="企业信息").click()
    page.get_by_role("button", name="切换到此企业").click()
    page.get_by_role("link", name="行动方案").click()
    page.get_by_role("button", name="在线检索前 5 位潜客").click()
    page.get_by_role("button", name="确认执行").click()
    expect(page.get_by_role("status")).to_contain_text("尚未配置 Brave Search API")
    page.get_by_role("link", name="客户跟进").click()
    page.get_by_label("客户", exact=True).fill("验收渠道客户")
    page.get_by_label("销售负责人", exact=True).fill("销售负责人")
    page.get_by_label("最近联系日").fill((datetime.now(timezone.utc)-timedelta(days=10)).date().isoformat())
    page.get_by_label("公开渠道资料链接").fill("https://www.instagram.com/browser_test_fixture/")
    page.get_by_label("对话记录", exact=True).fill("客户：Could you send the product specifications?")
    page.get_by_role("button", name="保存并提取需求").click()
    page.get_by_role("button", name="AI 帮你一键运维").click()
    page.get_by_role("button", name="确认发送").click()
    expect(page.get_by_role("link", name="打开渠道会话 ↗")).to_have_attribute(
        "href", "https://ig.me/m/browser_test_fixture")
    page.get_by_role("link", name="执行追踪").click()
    page.get_by_role("button", name="查看排程", exact=True).click()
    expect(page.get_by_text("等待原采购", exact=True)).to_be_visible()
    assert not errors, errors
    page.close()


def main():
    var = ROOT / "var"
    var.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=var) as temporary:
        directory = Path(temporary)
        database = directory / "platform.sqlite3"
        api_port, supply_port = port(), port()
        while api_port == supply_port:
            supply_port = port()
        env = os.environ.copy()
        for key in ("TRANSEA_SEARCH_KEY", "TRANSEA_MESSAGE_WEBHOOK", "TRANSEA_MESSAGE_STATUS_URL",
                    "TRANSEA_ORDER_SUPPLY_URL", "TRANSEA_HEGUI_AUTO_COLLECT"):
            env.pop(key, None)
        env.update(TRANSEA_PLATFORM_DB=str(database), TRANSEA_DB=str(directory / "hegui.sqlite3"),
                   TRANSEA_SUPPLY_URL=f"http://127.0.0.1:{supply_port}", RESCUE_STATE_DIR=str(directory / "supply"),
                   RESCUE_ENGINE="local", PORT=str(supply_port), TRANSEA_EMBEDDED_WORKERS="1")
        base = f"http://127.0.0.1:{api_port}"
        commands = [
            (api_port, [sys.executable, "-m", "uvicorn", "transea.app:app", "--host", "127.0.0.1", "--port", str(api_port)]),
            (supply_port, ["node", "gongyinglian/server.mjs"]),
        ]
        logs = directory / "services.log"
        with logs.open("wb") as logfile:
            services = []
            try:
                for number, command in commands:
                    service = subprocess.Popen(command, cwd=ROOT, env=env, stdout=logfile, stderr=subprocess.STDOUT,
                                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    services.append(service)
                    wait_for_port(number, service)
                sys.path.insert(0, str(ROOT))
                with sync_playwright() as playwright:
                    channel = os.getenv("TRANSEA_TEST_BROWSER", "msedge" if os.name == "nt" else "")
                    browser = playwright.chromium.launch(channel=channel or None, headless=True)
                    try:
                        desktop_paths(browser, base)
                        tracked_order(browser, base, database)
                    finally:
                        browser.close()
            except Exception:
                print(logs.read_text(encoding="utf-8", errors="replace")[-7000:], file=sys.stderr)
                raise
            finally:
                for service in reversed(services):
                    service.terminate()
                    try:
                        service.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        service.kill()
                        service.wait()
    print("PASS: desktop navigation, progress polling, approval, PNG download, channel fallback, supply demo")
    print("PASS: mobile CRM → linked order → reminder → pause/resume → evidence → delivery → feedback")


if __name__ == "__main__":
    main()
