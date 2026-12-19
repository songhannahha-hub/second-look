"""Click through the real page in Chrome and save screenshots to docs/img.

Optional: needs `pip install playwright` and a local Chrome. Start the app first
(make demo), then: python scripts/browser_check.py http://127.0.0.1:8000
"""

import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
IMG = Path(os.getenv("SECOND_LOOK_SCREENSHOTS", Path(__file__).resolve().parent.parent / "docs" / "img"))
IMG.mkdir(parents=True, exist_ok=True)
errors: list[str] = []
passed = 0


def ok(name: str, cond: bool) -> None:
    global passed
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        raise SystemExit(1)
    passed += 1


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome") or p.chromium.executable_path, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1360, "height": 1000})
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL)

    def title(text: str) -> bool:
        try:
            pg.wait_for_function("t => document.querySelector('.act h1')?.textContent.includes(t)", arg=text, timeout=5000)
            return True
        except Exception:
            print("      saw:", pg.inner_text(".act h1"), "| notice:", pg.inner_text("#notice"))
            return False

    def note(text: str) -> bool:
        pg.wait_for_function("t => document.querySelector('#notice').textContent.includes(t)", arg=text, timeout=5000)
        return True

    def transfer(v: str) -> None:
        pg.locator(f"label:has(input[name=transfer][value={v}])").click()

    ok("opens on T02 with a confirmed transfer", title("Combine both hubs"))
    pg.locator("#translate").click()
    ok("English glosses preserve Vietnamese", "wore me out" in pg.inner_text("#messages") and "đuối" in pg.inner_text("#messages"))
    pg.locator("#translate").click()
    pg.get_by_role("button", name="Reset").click(); note("Reset")  # noqa: E702
    transfer("pending"); ok("pending goes to dispatch", title("Check the transfer"))  # noqa: E702
    transfer("closed"); ok("closed asks the buyer", title("Ask the buyer about two"))  # noqa: E702
    pg.screenshot(path=IMG / "ask.png")
    pg.locator(".cite").first.click()
    ok("a citation highlights its words", pg.locator(".msg.lit mark").count() == 1)
    pg.fill("#hold", "20"); pg.press("#hold", "Tab"); ok("a hold makes it impossible", title("Don't promise"))  # noqa: E702
    ok("says what changed", "from 0 to 20" in pg.inner_text(".was"))
    pg.fill("#hold", "-5"); pg.press("#hold", "Tab"); pg.wait_for_timeout(300); ok("a negative hold is refused", title("Don't promise"))  # noqa: E702
    pg.fill("#hold", "0"); pg.press("#hold", "Tab"); title("Ask the buyer about two")  # noqa: E702
    pg.get_by_role("button", name="Sales claims approval").click(); pg.wait_for_function("document.querySelectorAll('.msg').length === 5")  # noqa: E702
    ok("a sales claim grants nothing", title("Ask the buyer about two"))
    pg.get_by_role("button", name="Buyer agrees to two trips").click(); ok("a yes to the question allows two trips", title("Deliver in two trips"))  # noqa: E702
    pg.fill("#approver", "Mai"); pg.get_by_role("button", name="Approve", exact=True).click()  # noqa: E702
    pg.get_by_role("button", name="Hold the stock").wait_for()
    pg.get_by_role("button", name="Let another order").click(); note("Another order")  # noqa: E702
    pg.get_by_role("button", name="Hold the stock").click(); ok("a competing hold voids the approval", note("Changed after approval"))  # noqa: E702
    ok("and the new answer is shown", title("Don't promise"))
    pg.get_by_role("button", name="Reset").click(); ok("reset restores", title("Combine both hubs"))  # noqa: E702
    pg.fill("#approver", "Mai"); pg.get_by_role("button", name="Approve", exact=True).click()  # noqa: E702
    pg.get_by_role("button", name="Hold the stock").click(); ok("an undisturbed approval holds stock", note("Stock held"))  # noqa: E702
    pg.screenshot(path=IMG / "held.png", full_page=True)
    pg.get_by_role("button", name="Release the hold").click(); ok("release works", note("released"))  # noqa: E702
    pg.fill("#approver", "Mai")
    pg.get_by_role("button", name="Approve", exact=True).click()
    pg.get_by_role("button", name="Hold the stock").wait_for()
    pg.get_by_role("button", name="Reset").click()
    note("Reset")
    ok("reset clears unused approval", pg.locator("#approver").count() == 1 and not pg.get_by_text("Hold the stock", exact=True).count())
    pg.select_option("#reader", "sql"); ok("SQL result cannot be approved", pg.get_by_text("can't be approved").wait_for() is None)  # noqa: E702
    ok("Claude is off, not faked", pg.locator("#reader option[value=claude]").is_disabled())
    pg.select_option("#reader", "rules")
    pg.get_by_text("Compare other methods").click(); pg.get_by_text("Engineer view").click()  # noqa: E702
    ok("details open", pg.locator("details[open]").count() == 2)
    pg.screenshot(path=IMG / "engineer.png", full_page=True)
    pg.get_by_role("button", name="Start a new one").click()
    pg.fill("#new-text", "Cho chị 25 bộ nha, giao đúng một lượt"); pg.get_by_role("button", name="Start", exact=True).click()  # noqa: E702
    ok("a conversation typed from scratch works", title("Send it all from hub 1"))
    pg.get_by_role("button", name="Start a new one").click()
    pg.fill("#new-style", "LB-9999"); pg.fill("#new-text", "x 5 bộ"); pg.get_by_role("button", name="Start", exact=True).click()  # noqa: E702
    ok("an unknown product is explained", note("LB-9999"))
    errors[:] = [e for e in errors if "422" not in e and "409" not in e]  # expected refusals logged by Chrome
    pg.get_by_role("button", name="Test results").click(); pg.locator("#results table").first.wait_for()  # noqa: E702
    pg.screenshot(path=IMG / "results.png", full_page=True)
    ok("results show denominators", "/104" in pg.inner_text("#results"))
    saved = pg.request.get(URL + "/api/results").json()["test"].get("models", {})
    for model, usage in saved.items():
        card = pg.locator(f'.metricGrid article:has(h2[title="{model}"])')
        ok("saved usage matches report for " + model,
           f'{usage["requests"]} reads' in card.inner_text() and
           (usage["usd"] is None or f'${usage["usd"]:.5f} total' in card.inner_text()))

    ok("uncertainty uses conversation counts", "66% – 94%" in pg.inner_text(".metricGrid"))
    ok("a routing miss can still pass plan checks", "plan passed" in pg.inner_text(".impact"))
    pg.locator(".gallery select").select_option(index=1)
    ok("development cases switch", pg.locator(".gallery select").input_value()=="1")
    pg.get_by_label("Routing policy", exact=True).select_option("ask_if_missing")
    ok("routing comparison recomputes", "57/104" in pg.inner_text(".metricGrid"))
    ok("router comparison isolates interpretation", "22" in pg.inner_text(".policy-impact"))
    pg.get_by_label("Routing policy", exact=True).select_option("outcome_aware")
    ok("outcome-aware routing keeps necessary questions", "10 / 10" in pg.inner_text(".policy-impact") and
       pg.locator(".policy-impact strong").first.inner_text() == "0")
    pg.set_viewport_size({"width": 320, "height": 844})
    ok("test results fit narrow mobile", pg.evaluate("document.documentElement.scrollWidth") <= 320)
    pg.set_viewport_size({"width": 1360, "height": 1000})
    pg.locator("#tab-desk").click()
    pg.locator("#search").fill("T02")
    pg.locator(".ticket").first.click()
    pg.wait_for_function("document.querySelector('#example').value==='T02'")
    pg.locator("#search").fill("")
    pg.select_option("#filter","Clarify")
    ok("decision filter", pg.locator(".ticket span").count()>0 and set(pg.locator(".ticket span").all_text_contents())=={"Clarify"})
    pg.select_option("#filter","")
    pg.get_by_role("button", name="Reset").click()
    note("Reset")
    for i, label in enumerate(["Combine both hubs","Check the transfer","Ask the buyer about two","Don't promise"]):
        pg.locator(".rail button").nth(i).click()
        ok("preset "+str(i),title(label))
    pg.fill("#qty","65")
    pg.locator("#quantity button").click()
    ok("quantity correction",title("Send it all from hub 1") and "65 packs" in pg.inner_text("#summary"))
    pg.get_by_role("button", name="Reset").click()
    ok("reset restores 120",title("Combine both hubs") and "120 packs" in pg.inner_text("#summary"))
    pg.locator(".rail button").nth(2).click()
    title("Ask the buyer about two")
    pg.get_by_text("Require one delivery (PO)").click()
    ok("signed restriction",title("Don't promise"))
    pg.get_by_role("button", name="Reset").click()
    note("Reset")

    k = b.new_page(viewport={"width": 1360, "height": 900}); k.goto(URL); k.wait_for_selector(".act h1")  # noqa: E702
    k.keyboard.press("Tab"); ok("first Tab reaches the skip link", k.evaluate("document.activeElement.className") == "skip")  # noqa: E702
    k.locator("input[name=transfer]:checked").focus(); k.keyboard.press("ArrowRight")  # noqa: E702
    k.wait_for_function("document.querySelector('.act h1').textContent.includes('dispatch')")
    ok("arrow keys change the transfer and keep focus", k.evaluate("document.activeElement.value") == "pending")
    for w in (1440, 1280, 1024, 390, 320):
        m = b.new_page(viewport={"width": w, "height": 844}); m.goto(URL); m.wait_for_selector(".act h1")  # noqa: E702
        ok(f"no sideways scroll at {w}px", m.evaluate("document.documentElement.scrollWidth") <= w)
        if w == 390:
            m.screenshot(path=IMG / "mobile.png", full_page=True)
    ok("no console errors", not errors)
    b.close()
print(f"\n{passed} browser checks passed")
