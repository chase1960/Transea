"""Headless smoke checks for the actual locally served UI; no model calls."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page.on("pageerror", lambda error: errors.append(str(error)))
        response = page.goto("http://127.0.0.1:8765", wait_until="networkidle")
        assert response.status == 200
        page.wait_for_function("document.querySelector('#margin').textContent !== '—'")
        assert page.locator(".market-card").count() == 3
        assert page.locator(".canvas-container").count() == 1
        page.wait_for_function("canvas && canvas.getObjects().some(o => o.text === 'Everyday cooking, less fuss.')")
        page.evaluate("canvas.getObjects().find(o => o.text === 'HEARTH').set('text', 'HEARTH EDITED A')")
        state = page.request.get("http://127.0.0.1:8765/api/workspace").json()
        if state["simulation"]["metadata"]["status"] == "complete":
            assert page.locator("#interviews .response").count() == 3
            assert page.locator("#conceptResponses .response").count() == 3
            assert "已完成" in page.locator("#simStatus").inner_text()
        page.locator('[data-concept="B"]').click()
        page.wait_for_function("document.querySelector('#hypothesis').textContent.includes('规格')")
        page.wait_for_function("canvas.getObjects().some(o => o.text === 'Know what fits your kitchen.')")
        page.locator('[data-concept="A"]').click()
        page.wait_for_function("canvas.getObjects().some(o => o.text === 'Everyday cooking, less fuss.')")
        assert page.evaluate("canvas.getObjects().some(o => o.text === 'HEARTH EDITED A')")
        # A cached canvas restores asynchronously. Quick switches must not save
        # its temporary empty state over either version.
        page.evaluate("document.querySelector('[data-concept=B]').click(); document.querySelector('[data-concept=A]').click(); document.querySelector('[data-concept=B]').click()")
        page.wait_for_function("currentConcept === 'B' && canvas.getObjects().some(o => o.text === 'Know what fits your kitchen.')")
        page.locator('[data-concept="A"]').click()
        page.wait_for_function("currentConcept === 'A' && canvas.getObjects().some(o => o.text === 'HEARTH EDITED A')")
        page.evaluate("canvas.getObjects().find(o => o.text === 'HEARTH EDITED A').set('text', 'HEARTH'); canvas.requestRenderAll()")
        page.locator('select[name="market"]').select_option("DE")
        page.wait_for_function("document.querySelector('#risks').textContent.includes('目标版本 230 V')")
        assert "阻塞" in page.locator("#risks").inner_text()
        page.locator('input[name="capacity_l"]').fill("6")
        page.wait_for_function("document.querySelector('#changes').textContent.includes('容量变更')")
        page.locator('input[name="price"]').fill("1")
        page.wait_for_function("document.querySelector('#breakEven').textContent === '毛利非正'")
        with page.expect_download() as event:
            page.locator("#export").click()
        report = event.value
        target = ROOT / "outputs/ui-decision.md"
        report.save_as(target)
        assert "真人反馈：0" in target.read_text(encoding="utf-8")
        page.locator('select[name="market"]').select_option("US")
        page.locator('input[name="capacity_l"]').fill("5")
        page.wait_for_function("document.querySelector('#breakEven').textContent !== '毛利非正'")
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(ROOT / "outputs/workbench-desktop.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Mobile page overflows horizontally"
        page.screenshot(path=str(ROOT / "outputs/workbench-mobile.png"), full_page=True)
        assert not errors, errors
        browser.close()
    output = {"status": "passed", "checks": ["page load", "initial A artwork", "A/B round trip with edits preserved", "rapid A/B switching", "electrical mismatch", "capacity propagation", "negative margin", "report export", "mobile render"], "page_errors": errors}
    (ROOT / "outputs/ui-check.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output))


if __name__ == "__main__":
    check()
