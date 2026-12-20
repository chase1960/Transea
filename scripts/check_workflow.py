"""Verify the main Transea journeys in an isolated local browser session."""
import os
from pathlib import Path
import socket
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


def desktop_paths(browser, base):
    page = browser.new_page(viewport={"width": 1440, "height": 1024}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/#market")
    expect(page.locator("#profiles")).to_be_visible()
    expect(page.locator("#pricing")).to_be_visible()
    expect(page.locator("#project-board").locator("#overview")).to_be_visible()
    expect(page.locator("#signal")).to_be_visible()
    page.locator("#signal [name=headline]").fill("展示验收信号")
    page.locator("#signal [name=source]").fill("本地验收")
    page.locator("#signal button[type=submit]").click()
    expect(page.get_by_text("展示验收信号", exact=True)).to_be_visible()
    assert page.request.get(base+"/api/hearth/signals?market=US").json()["items"][0]["headline"] == "展示验收信号"

    page.locator("#check-risk").click()
    page.locator("#approve").click()
    expect(page.locator("#records-control select")).to_be_visible()
    record = page.request.get(base+"/api/hearth/compliance/history").json()[0]
    detail = page.request.get(base+"/api/hearth/compliance/"+record["id"]+"/review")
    assert detail.ok and detail.json()["id"] == record["report"]["id"]

    page.goto(base + "/#action")
    expect(page.get_by_role("heading", name="海外营销方案")).to_be_visible()
    page.locator("#make-image").click()
    with page.expect_download() as download:
        page.locator("#approve").click()
    assert download.value.suggested_filename.endswith(".png")
    page.locator("#order [name=sentence]").fill("向美国出货 500 台")
    page.locator("#order button[type=submit]").click()
    page.locator("#approve").click()
    expect(page.locator("#node-list")).to_contain_text("US · AF-50-DEMO × 500")
    order = page.request.get(base+"/api/hearth/orders").json()[0]
    assert order["quantity"] == 500 and order["market"] == "US"
    page.locator("[data-complete]").first.click()
    page.locator("#supply").click()
    expect(page.get_by_text("等待原采购", exact=True)).to_be_visible()
    assert not errors, errors
    page.close()


def mobile_paths(browser, base):
    page = browser.new_page(viewport={"width":390,"height":844}, is_mobile=True)
    page.goto(base + "/#crm")
    expect(page.locator("#contact")).to_be_visible()
    page.locator("#contact [name=name]").fill("展示验收客户")
    page.locator("#contact [name=sales_owner]").fill("海外销售")
    page.locator("#contact [name=messages]").fill("客户：I am ready to order 500 units.")
    page.locator("#contact button[type=submit]").click()
    expect(page.get_by_text("展示验收客户", exact=True)).to_be_visible()
    contacts = page.request.get(base+"/api/hearth/contacts").json()
    assert contacts[0]["name"] == "展示验收客户" and contacts[0]["segment"] == "high"
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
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
                    "TRANSEA_ORDER_SUPPLY_URL", "TRANSEA_HEGUI_AUTO_COLLECT", "DEEPSEEK_API_KEY"):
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
                        mobile_paths(browser, base)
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
    print("PASS: market display, signal persistence, compliance review, PNG download, order and supply plan")
    print("PASS: mobile CRM persists a high-intent contact")


if __name__ == "__main__":
    main()
