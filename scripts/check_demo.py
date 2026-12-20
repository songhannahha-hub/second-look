"""Browser verification of our hosted demo using disposable, anonymous sessions."""
import json
import os
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = sys.argv[1].rstrip("/")
if URL != "https://localhost" and not re.fullmatch(r"https://second-look(?:-[a-z0-9]+)*\.onrender\.com", URL):
    raise SystemExit("Expected the HTTPS Second Look service URL.")
SHOTS = Path(os.getenv("SECOND_LOOK_SCREENSHOTS", "runs/demo-check"))
SHOTS.mkdir(parents=True, exist_ok=True)


def check_assets(page):
    response = page.goto(URL, timeout=120000)
    assert response.ok and page.url == URL + "/"
    assert response.body() == (ROOT / "secondlook/web/index.html").read_bytes()
    assert "connect-src 'self'" in response.headers["content-security-policy"]
    for file in ("app.js", "style.css"):
        r = page.request.get(URL + "/web/" + file)
        assert r.ok and r.body() == (ROOT / "secondlook/web" / file).read_bytes()
    expect(page.locator(".act h1")).to_contain_text("Combine both hubs", timeout=20000)
    expect(page.locator("#mode")).to_have_text("Offline demo")
    expect(page.locator("#reader option[value=claude]")).to_be_disabled()
    cookie = next(c for c in page.context.cookies() if c["name"] == "__Host-desk")
    assert cookie["secure"] and cookie["httpOnly"] and cookie["sameSite"] == "Strict"
    assert page.request.get(URL + "/api/session").json()["claude"]["on"] is False
    page.evaluate("document.fonts.ready")


def check_isolation(a, b):
    a.fill("#approver", "Demo")
    a.get_by_role("button", name="Approve", exact=True).click()
    a.get_by_role("button", name="Hold the stock").click()
    expect(a.get_by_role("button", name="Release the hold")).to_be_visible()
    for page, held in [(a, True), (b, False)]:
        assert bool(page.request.get(URL + "/api/cases/T02").json()["hold"]) == held
    a.get_by_role("button", name="Release the hold").click()
    expect(a.locator("#notice")).to_contain_text("released")


def check_scenarios(page):
    session = page.request.get(URL + "/api/session").json()
    assert len(session["examples"]) == 26
    for case in session["examples"]:
        code = case["id"]

        def decision(r):
            return r.request.method == "GET" and urlsplit(r.url).path == f"/api/cases/{code}"

        with page.expect_response(decision) as change:
            page.select_option("#example", code)
        assert change.value.ok
        expected = change.value.json()["alternatives"]
        assert len(expected) == 4
        for i, scenario in enumerate(expected):
            button = page.locator(f"#scenario-{i}")
            with page.expect_response(decision) as read:
                button.click()
            result = read.value.json()["decision"]
            assert result["situation"] == scenario["situation"] and result["action"] == scenario["action"]
            expect(button).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".act h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("All 104 scenario switches passed across the 26 demo and development cases.")


def check_reports(page):
    page.locator("#tab-results").click()
    expect(page.get_by_text("Recorded Claude results", exact=True)).to_be_visible()
    reports = page.request.get(URL + "/api/results").json()
    for split in ("dev", "test"):
        assert len(reports[split]["models"]) == 3
        for d in (ROOT / "reports/results").glob(split + "-claude-*"):
            meta = json.loads((d / "manifest.json").read_text())["claude"]
            name = meta["model"] + " · " + meta["prompt_and_schema"][:8]
            scores = json.loads((d / "scores.json").read_text())
            assert reports[split]["models"][name] == scores["usage"]
            for k, v in scores["results"].items():
                if k.startswith("claude/"):
                    assert reports[split]["results"][k.replace("claude/", name + "/")] == v
    page.screenshot(path=SHOTS / "results.png")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium") or p.chromium.executable_path)
    pages = [browser.new_page(viewport={"width": w, "height": h}) for w, h in ((1440, 930), (390, 844))]
    desktop, phone = pages
    errors, external = [], []
    for page, label in zip(pages, ("desktop", "mobile")):
        page.on("pageerror", lambda _: errors.append(True))
        page.on("request", lambda r: external.append(True) if not r.url.startswith(URL + "/") else None)
        check_assets(page)
        page.screenshot(path=SHOTS / (label + ".png"))
    check_isolation(desktop, phone)
    for i, title in enumerate(("Combine both hubs", "Check the transfer", "Ask the buyer", "Don't promise")):
        phone.locator(f"#scenario-{i}").click()
        expect(phone.locator(".act h1")).to_contain_text(title)
    check_scenarios(desktop)
    check_reports(desktop)
    assert not errors and not external
    print("Verified anonymous access, separate holds, offline controls, asset hashes and six recorded reports.")
    browser.close()
