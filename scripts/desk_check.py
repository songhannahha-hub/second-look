"""Drive the merchant desk in Chromium. Starts its own servers, uses no network and no key.

python scripts/desk_check.py [screenshot folder]
Needs Playwright with Chromium. Every assertion reads the page the way a merchant would.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs/img/desk")
SHOTS.mkdir(parents=True, exist_ok=True)
PYTHON = ROOT / ".venv/bin/python"
passed, errors = [], []


def ok(name, condition=True):
    print(("ok    " if condition else "FAIL  ") + name)
    if not condition:
        raise SystemExit(f"Stopped at: {name}")
    passed.append(name)


def serve(factory, folder, **env):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen(
        [PYTHON if PYTHON.exists() else sys.executable, "-m", "uvicorn", factory, "--factory", "--port", str(port), "--no-access-log", "--log-level", "warning", "--app-dir", str(ROOT)],
        cwd=folder, env={**os.environ, "SL_AI_LIVE": "0", "ANTHROPIC_API_KEY": "", "PYTHONPATH": f"{ROOT}:{ROOT / 'tests'}", **env},
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/desk/", timeout=1)
            return p, url
        except OSError:
            time.sleep(0.1)
    raise SystemExit("The desk did not start")


class Desk:
    def __init__(self, browser, url, width=1440, height=900, query="", touch=False):
        self.ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch, reduced_motion="reduce")
        self.page = self.ctx.new_page()
        self.wide = width >= 768
        self.outside = []
        self.page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not re.search(r"\b(409|429|503)\b|ERR_FAILED|ERR_INTERNET", m.text) else None)
        self.page.on("pageerror", lambda e: errors.append(str(e)))
        self.page.on("request", lambda r: self.outside.append(r.url) if not r.url.startswith((url, "data:")) else None)
        self.url = url
        self.page.goto(url + "/desk/" + query)
        self.settle()

    def settle(self):
        expect(self.page.locator(".ghost, .wait, .comp").first).to_be_visible(timeout=10000)
        for _ in range(2):  # a reading is often followed by a reply
            expect(self.page.locator(".sk, .busy")).to_have_count(0, timeout=15000)
            self.page.wait_for_timeout(130)

    def shot(self, name):
        self.page.screenshot(path=str(SHOTS / f"{name}.png"))

    def order(self):
        if not self.wide:
            self.page.locator(".strip").click()

    def shut(self):
        if not self.wide:
            self.page.locator("dialog[open] .sheet-head .btn").click()

    def send(self):
        self.page.locator(".ghost .btn-main").click()
        self.settle()

    def next(self):
        self.page.locator(".demo-n").click()
        self.settle()

    def play(self, text):
        self.page.locator(".demo > .btn-dark").click()
        self.page.locator("dialog[open] textarea").fill(text)
        self.page.get_by_role("button", name="Send as customer").click()
        self.settle()

    def pick(self, label):
        self.page.locator(".demo > .btn-dark").click()
        self.page.locator("dialog[open] .demo-s li button", has_text=label).first.click()
        self.settle()

    def press(self, name):
        self.page.get_by_role("button", name=name, exact=True).first.click()
        self.settle()

    def chat(self, name):
        if not self.wide:
            self.page.get_by_role("button", name="All conversations").click()
        self.page.locator(".row", has_text=name).first.click()
        self.settle()

    def api(self, path="/view?chat=tuan"):
        return self.page.evaluate("p => fetch('/desk/api' + p).then(r => r.json())", path)

    def text(self, css):
        return " ".join(self.page.locator(css).all_inner_texts())

    def no_overflow(self, where):
        wide = self.page.evaluate("document.documentElement.scrollWidth - innerWidth")
        clipped = self.page.evaluate("""() => [...document.querySelectorAll('button, .ghost, .b, .line-b, .step-c, dialog[open] *')].filter(e => {
          const r = e.getBoundingClientRect(); return r.width && r.height && getComputedStyle(e).visibility !== 'hidden' && !e.closest('.sr') && !e.classList.contains('sr') && (r.right > innerWidth + 1 || r.left < -1) }).map(e => e.className + ' ' + e.innerText?.slice(0, 40))""")
        ok(f"{where}: nothing runs off the side", wide <= 0 and not clipped or print(wide, clipped))


def story(d, shots=None):
    """The whole order, through the interface, to confirmation and back to review."""
    snap = lambda n: shots and d.shot(f"{shots}-{n}")  # noqa: E731
    snap("01-first-open")
    expect(d.page.locator(".g-t")).to_contain_text("tổng 15 bộ đúng không ạ")
    d.order()
    d.page.locator(".line-b").first.click()
    expect(d.page.locator(".l-x .quote").first).to_contain_text("5 bộ đen và 10 bộ trắng")
    ok("opening a line shows the customer's own words")
    d.page.locator(".line-b").first.click()
    d.shut()
    d.send()
    d.next()
    d.send()
    d.next()
    expect(d.page.locator(".tag").last).to_contain_text("Black L")
    v = d.api()["chat"]["order"]
    ok("move and size change give 7 black and 8 white, size L", [(x["quantity"], x["color"], x["size"]) for x in v["lines"]] == [(7, "black", "L"), (8, "white", "L")])
    ok("only 6 white are on the shelf, so 2 are short", v["short"][0]["short"] == 2)
    if d.wide:
        ok("the message is stitched to both lines", d.page.locator(".thread .st").count() == 2)
    expect(d.page.locator(".m.customer").last).to_be_in_viewport()
    ok("latest change stays in the chat viewport beside the reply",
       d.page.locator(".msgs").evaluate("el => el.scrollHeight - el.clientHeight - el.scrollTop < 4"))
    snap("02-change")
    d.send()
    d.next()
    expect(d.page.locator(".g-t")).to_contain_text("xin lỗi anh")
    expect(d.page.locator(".g-t")).to_contain_text("30.000đ")
    ok("an upset customer gets an apology and the fee first")
    d.send()
    d.next()
    d.order()
    expect(d.page.locator(".step-c")).to_contain_text("hidden from the AI")
    snap("03-check-address")
    d.press("Looks right")
    d.shut()
    d.send()
    d.next()
    ok("the workshop's answer unlocks the courier step", d.api()["chat"]["order"]["next"] == "courier")
    d.next()
    expect(d.page.locator(".ghost h2")).to_contain_text("Exact dates")
    snap("04-offer-dates")
    d.send()
    ok("the dates are out for an answer, nothing can be confirmed", d.api()["chat"]["order"]["next"] == "wait" and not d.api()["chat"]["order"]["can_confirm"])
    d.next()
    d.order()
    expect(d.page.locator(".step-c")).to_contain_text("agree to these exact terms")
    snap("05-check-consent")
    ok("a yes is not recorded until the merchant checks it", d.api()["chat"]["order"]["options"][0]["scope"] == "schedule")
    d.press("Yes, they agreed")
    expect(d.page.locator(".step-c")).to_contain_text("Who pays for the extra trip")
    d.press("I’ll pay")
    d.shut()
    expect(d.page.locator(".ghost h2")).to_contain_text("Final terms")
    expect(d.page.locator(".g-t")).to_contain_text("Tổng 1.605.000đ")
    snap("06-final-terms")
    d.send()
    ok("agreeing to dates did not agree to the total", not d.api()["chat"]["order"]["can_confirm"])
    d.next()
    d.order()
    d.press("Yes, they agreed")
    snap("07-ready")
    ok("everything is settled at 1,605,000đ", d.api()["chat"]["order"]["can_confirm"] and d.api()["chat"]["order"]["money"]["total"] == 1605000)
    d.page.locator(".cbar .btn-main:visible").last.click()
    d.settle()
    ok("the order is confirmed", d.api()["chat"]["order"]["status"] == "confirmed")
    snap("08-confirmed")
    d.shut()
    d.pick("Workshop delay")
    v = d.api()["chat"]["order"]
    ok("the delay reopens the order and the old yes stops counting", v["status"] == "review" and not v["can_confirm"] and v["agreed_total"] == 1605000)
    d.order()
    expect(d.page.locator(".agreed")).to_contain_text("no longer covers this order")
    snap("09-reopened")
    d.shut()


def desktop(b, url):
    d = Desk(b, url)
    story(d, "desktop")
    d.no_overflow("desktop")
    n = d.api()["version"]
    d.page.reload()
    d.settle()
    ok("a reload brings back the same conversation and state", d.api()["version"] == n and d.page.locator(".done-l").count() == 1)
    ok("the page never contacted another host", not d.outside)
    # Another customer's order is untouched by this one's changes.
    ok("other orders kept their state", d.api("/view?chat=linh")["chat"]["order"]["status"] == "draft")
    d.ctx.close()


def drafts(b, url):
    d = Desk(b, url)
    box = d.page.locator(".comp textarea")
    box.fill("Dạ để em kiểm tra rồi báo anh nha")
    d.page.wait_for_timeout(700)
    expect(d.page.locator(".row.on")).to_contain_text("Draft saved")
    tall = d.page.evaluate("[...document.querySelectorAll('.row')].filter(r => r.getBoundingClientRect().height > 90).length")
    ok("a saved draft keeps its inbox row on three lines", tall == 0)
    d.chat("Chị Linh")
    ok("a draft never follows you to another customer", box.input_value() == "")
    box.fill("Phí ship Đà Nẵng 45.000đ chị nhé")
    d.chat("Anh Tuấn")
    ok("each customer keeps their own draft", box.input_value().startswith("Dạ để em"))
    d.next()
    ok("a new message leaves the draft alone", box.input_value().startswith("Dạ để em"))
    expect(d.page.locator(".ghost.compact")).to_contain_text("wrote again after you started")
    d.shot("desktop-10-draft-kept")
    d.page.reload()
    d.settle()
    ok("drafts survive a reload", box.input_value().startswith("Dạ để em"))
    other = d.ctx.new_page()
    other.goto(d.url + "/desk/")
    other.locator(".comp textarea").wait_for()
    other.wait_for_timeout(500)
    other.locator(".comp textarea").fill("Bản nháp ở cửa sổ khác")
    other.wait_for_timeout(800)
    box.press("Control+End")
    box.press_sequentially(" ạ")
    expect(d.page.locator(".toast")).to_contain_text("another window")
    ok("two windows never overwrite each other's draft silently", box.input_value().endswith(" ạ"))
    other.close()
    d.press("Add to my draft")
    ok("adding a suggestion keeps what was typed", "Dạ để em" in box.input_value() and "\n" in box.input_value())
    box.press("Enter")
    d.settle()
    ok("sending clears only this draft", box.input_value() == "" and "Dạ để em" in d.text(".m.shop"))
    d.chat("Chị Linh")
    ok("the other draft is still there", box.input_value().startswith("Phí ship"))
    d.ctx.close()


def offline(b, url):
    """Free-form messages with live AI off: nothing is guessed, and the merchant can still work."""
    d = Desk(b, url)
    d.play("lấy thêm 3 bộ be size M giao trước thứ Năm nha")
    before = d.api()["chat"]["order"]["lines"]
    expect(d.page.locator(".step-c")).to_contain_text("Read this one yourself")
    expect(d.page.locator(".step-c")).to_contain_text("Live AI is off")
    ok("an unknown message changes nothing", len(before) == 2)
    d.shot("desktop-11-read-by-hand")
    d.page.get_by_role("button", name="It changes nothing").click()
    expect(d.page.locator(".cue")).to_contain_text("a delivery deadline")
    ok("a message with a deadline cannot be waved through silently")
    d.page.get_by_label("Changes the order").check()
    d.page.locator(".sub .btn", has_text="Add item").click()
    led = d.page.locator(".sub .led")
    led.locator("select").nth(1).select_option("beige")
    led.locator("select").nth(2).select_option("M")
    led.get_by_role("textbox", name="Quantity").fill("3")
    led.get_by_role("button", name="Add", exact=True).click()
    d.page.get_by_label("Needs it by a date").check()
    d.page.locator(".sub input[type=date]").fill("2026-12-31")
    d.press("Record what it says")
    o = d.api()["chat"]["order"]
    ok("a hand reading adds the line and keeps the deadline open", [x["quantity"] for x in o["lines"]] == [5, 10, 3] and o["conditions"][0]["day"] == "2026-12-31")
    ok("the new line cites the customer's words", o["lines"][2]["sources"] == [1])
    d.page.locator(".asst form input").fill("Khách này có đáng tin không?")
    d.page.locator(".asst form input").press("Enter")
    expect(d.page.locator(".asst")).to_contain_text("Open questions need live AI")
    ok("a private question that needs AI says so")
    d.press("Try a change")
    f = d.page.locator(".try")
    f.locator("select").nth(0).select_option(index=1)
    f.get_by_label("How many").fill("2")
    f.get_by_label("Make them").select_option("black")
    d.press("Work it out")
    expect(d.page.locator(".trial")).to_contain_text("The real order hasn’t changed")
    ok("the transfer calculator works offline and leaves the order alone", [x["quantity"] for x in d.api()["chat"]["order"]["lines"]] == [5, 10, 3])
    d.shot("desktop-12-private-calculator")
    d.press("Draft the question")
    ok("a private answer reaches the composer only as a draft", "đổi đơn" in d.page.locator(".comp textarea").input_value() and d.page.locator(".m.shop").count() == 0)
    d.ctx.close()


def conditions(b, url):
    d = Desk(b, url)
    d.chat("Chị Linh")
    d.send()
    d.pick("Only if shipping is free")
    o = d.api("/view?chat=linh")["chat"]["order"]
    ok("free shipping is recorded as the customer's condition", o["next"] == "grant" and o["conditions"][0]["kind"] == "free_shipping")
    d.shot("desktop-13-customer-condition")
    ok("there is no control that drops a customer's condition", not re.search(r"ignore|waive|skip", d.text(".side"), re.I))
    d.pick("Will pay shipping after all")
    expect(d.page.locator(".step-c")).to_contain_text("Drops this condition: Free shipping")
    d.press("Record these terms")
    o = d.api("/view?chat=linh")["chat"]["order"]
    ok("only her own words dropped it, and the record shows where", o["conditions"] == [] and o["released"] and o["next"] == "recap")
    d.send()
    d.pick("Changes one item")
    o = d.api("/view?chat=linh")["chat"]["order"]
    ok("changing the order withdraws the open offer", not o["can_confirm"] and [x["quantity"] for x in o["lines"]] == [2, 1])
    d.pick("Asks for red")
    expect(d.page.locator(".g-t")).to_contain_text("không có màu đỏ")
    ok("a colour the shop doesn't sell is never promised")
    d.press("Undo")
    ok("undo restores the previous lines", [x["quantity"] for x in d.api("/view?chat=linh")["chat"]["order"]["lines"]] == [2, 1])
    d.chat("Emma Wilson")
    d.pick("Conditions on delivery")
    expect(d.page.locator(".says")).to_contain_text("Otherwise cancel")
    d.shot("desktop-14-conditional-acceptance")
    d.press("Record these terms")
    o = d.api("/view?chat=emma")["chat"]["order"]
    ok("conditional acceptance keeps both conditions open", {"by", "no_extra_fee"} <= {c["kind"] for c in o["conditions"]} and o["fallback"] and not o["can_confirm"])
    d.pick("Just exploring")
    ok("a what-if leaves the real order at 2", d.api("/view?chat=emma")["chat"]["order"]["lines"][0]["quantity"] == 2)
    expect(d.page.locator(".g-t")).to_contain_text("2,050,000đ")
    d.chat("Anh Minh")
    d.pick("Asks to split it")
    d.press("Record these terms")
    ok("a chat message can't override a signed single delivery", d.api("/view?chat=minh")["chat"]["order"]["next"] == "po")
    d.ctx.close()


def search(b, url):
    d = Desk(b, url)
    box = d.page.get_by_role("searchbox")

    def names(q):
        box.fill(q)
        d.page.wait_for_timeout(500)
        return [x.split("\n")[1] if len(x.split("\n")[0]) <= 2 else x.split("\n")[0] for x in d.page.locator(".row").all_inner_texts()]

    ok("search finds a name without accents", "Chị Thảo" in names("thao"))
    ok("accents typed in the search don't narrow it", set(names("Ánh")) == set(names("anh")) and "Anh Tuấn" in names("ÁNH"))
    ok("search finds English in a translated message", names("beige sets") == ["Chị Linh"])
    ok("đ matches d", "Chị Linh" in names("da nang"))
    d.shot("desktop-15-search")
    names("zzzz")
    expect(d.page.locator(".rows")).to_contain_text("Nothing matches")
    ok("an empty search explains itself")
    d.press("Clear search")
    d.ctx.close()


def long_content(b, url, width):
    d = Desk(b, url, width, 900 if width > 700 else 667, touch=width < 700)
    where = f"{width}px"
    d.play("Dạ " + "nguyễn trường thượng đẳng khuyến khích " * 18 + "https://example.invalid/" + "x" * 90)
    d.no_overflow(where + " with a long message")
    if width < 700:
        d.shot("phone-375-06-long-message")
    v = d.api()
    for i, (p, c, z, n) in enumerate([("shorts", "navy", "XL", 12345), ("polo", "navy", "L", 99999), ("cotton", "beige", "M", 7), ("shorts", "beige", "L", 41)]):
        d.page.evaluate("([v, l, k]) => fetch('/desk/api/chats/tuan/correct', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: k, expected: v, line: l})}).then(r => r.json())", [v["version"] + i, {"id": None, "product": p, "color": c, "size": z, "quantity": n}, f"long-line-{width}-{i}"])
    d.page.reload()
    d.settle()
    d.order()
    hit = d.page.evaluate("""() => [...document.querySelectorAll('.line-b')].filter(e => { const [a, q, s] = ['.l-n', '.l-c', '.l-q small'].map(k => e.querySelector(k).getBoundingClientRect()); return a.right > q.left + 1 || q.bottom > s.top + 1 || s.right > innerWidth }).length""")
    ok(f"{where}: quantities, prices and names never overlap on six lines", d.page.locator(".line-b").count() >= 6 and hit == 0)
    d.no_overflow(where + " with a long order")
    d.shot(("phone-375" if width < 700 else "desktop") + "-16-long-order")
    d.ctx.close()


def phone(b, url):
    d = Desk(b, url, 375, 667, touch=True)
    d.no_overflow("375px first open")
    small = d.page.evaluate("[...document.querySelectorAll('.g-a .btn, .demo .btn, .comp .btn, .strip')].filter(e => e.getBoundingClientRect().height < 43.5).map(e => e.className + ' ' + e.getBoundingClientRect().height)")
    ok("375px: main controls are at least 44px tall", not small or print(small))
    story(d, "phone-375")
    d.no_overflow("375px after the story")
    d.page.get_by_role("button", name="Ask your private assistant").click()
    expect(d.page.locator("dialog[open]")).to_contain_text("Only you can see this")
    ok("375px: private help has its own sheet, apart from the customer's messages", d.page.locator("dialog[open].lining").count() == 1)
    d.shot("phone-375-10-private")
    d.no_overflow("375px private sheet")
    d.page.locator("dialog[open] .sheet-head .btn").click()
    d.page.get_by_role("button", name="All conversations").click()
    d.shot("phone-375-11-inbox")
    d.no_overflow("375px inbox")
    d.ctx.close()


def faults(b, url):
    """Scripted provider: slow readings, cancellation, outages, races. Mock output, not AI results."""
    d = Desk(b, url)
    d.play("SLOW lấy 5 bộ")
    ok("a slow reading still ends in a checked state", d.api()["chat"]["pending"] is None)
    d.page.locator(".demo > .btn-dark").click()
    d.page.locator("dialog[open] textarea").fill("WAIT đổi giúp anh")
    d.page.get_by_role("button", name="Send as customer").click()
    expect(d.page.locator(".busy")).to_be_visible()
    d.shot("desktop-17-reading")
    d.page.locator(".comp textarea").fill("gõ trong lúc đang đọc")
    d.page.wait_for_timeout(700)
    ok("typing while a message is being read doesn't disturb the reading", d.page.locator(".busy").is_visible())
    d.page.locator(".busy .u").click()
    expect(d.page.locator(".step-c")).to_contain_text("You stopped the reading")
    ok("a reading can be stopped, and nothing changes", d.api()["chat"]["pending"]["held"] is None)
    d.page.wait_for_timeout(2600)
    ok("a stopped reading that finishes later is ignored", d.api()["chat"]["pending"] is not None)
    ok("the draft typed meanwhile is intact", d.page.locator(".comp textarea").input_value() == "gõ trong lúc đang đọc")
    d.press("Try the AI again")
    ok("the same message can be read again", d.api()["chat"]["pending"] is None)
    d.play("OUTAGE test")
    expect(d.page.locator(".step-c")).to_contain_text("isn’t available")
    ok("a provider outage is reported and changes nothing")
    d.shot("desktop-18-provider-down")
    d.press("It changes nothing")
    expect(d.page.locator(".ghost")).to_be_visible()
    ok("work continues by hand after an outage", d.api()["chat"]["pending"] is None)
    d.play("BROKEN output")
    ok("malformed output is never applied", d.api()["chat"]["pending"] is not None)
    d.press("It changes nothing")
    d.play("INVENT a price")
    ok("a reply with an unsupported claim falls back to standard wording", d.api()["chat"]["reply"]["source"] == "template")
    # Two windows act on the same order.
    other = d.ctx.new_page()
    other.goto(url + "/desk/")
    other.locator(".line-b").first.wait_for()
    other.wait_for_timeout(800)
    other.locator(".line-b").first.click()
    other.locator(".led .step button").last.click()
    v = d.api()
    line = v["chat"]["order"]["lines"][0]
    d.page.evaluate("([v, l]) => fetch('/desk/api/chats/tuan/correct', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: 'race-window-1', expected: v, line: {...l, quantity: 42}})}).then(r => r.status)", [v["version"], {k: line[k] for k in ("id", "product", "color", "size")}])
    other.get_by_role("button", name="Save correction").click()
    expect(other.locator(".toast")).to_contain_text("changed somewhere else")
    ok("an edit based on an old order is refused, not merged", d.api()["chat"]["order"]["lines"][0]["quantity"] == 42)
    other.close()
    d.page.reload()
    d.settle()
    # The connection drops.
    d.page.locator(".comp textarea").fill("Tin này không được mất")
    d.page.wait_for_timeout(700)
    d.ctx.set_offline(True)
    d.page.locator(".comp textarea").press("Enter")
    expect(d.page.locator(".toast")).to_contain_text("Not saved", timeout=8000)
    ok("a dropped connection keeps the text", d.page.locator(".comp textarea").input_value() == "Tin này không được mất")
    d.shot("desktop-19-offline")
    d.ctx.set_offline(False)
    d.page.locator(".comp textarea").press("Enter")
    d.settle()
    ok("sending again after reconnecting sends it once", d.text(".m.shop").count("Tin này không được mất") == 1 or print(d.text(".m.shop"), "|", d.text(".toast"), d.page.locator(".comp textarea").input_value()))
    d.ctx.close()


def to_dates(d):
    """Through the interface, up to the point where exact dates can be offered."""
    for _ in range(3):
        d.send()
        d.next()
    d.send()
    d.next()
    d.order()
    d.press("Looks right")
    d.shut()
    d.send()
    d.next()
    d.next()


def white(o):
    return next(x["id"] for x in o["lines"] if x["color"] == "white")


def item_terms(b, url, width=1440):
    """A careless scripted reader. The limits below must come from the software, not the reading."""
    wide = width >= 768
    d = Desk(b, url, width, 900 if wide else 667, touch=not wide)
    name = "desktop" if wide else "phone-375"
    to_dates(d)
    o = d.api()["chat"]["order"]
    ok(f"{name}: before the limit, the best schedule splits the white sets", sum(white(o) in t["items"] for t in o["options"][0]["drops"]) == 2)
    d.play("Đồ đen giao mấy lần cũng được, còn đồ trắng phải đủ một lần nha em")
    d.order()
    expect(d.page.locator(".says")).to_contain_text("More than one delivery is fine, but")
    expect(d.page.locator(".says")).to_contain_text("White cotton sets must come in one delivery")
    expect(d.page.locator(".step-c")).to_contain_text("found this limit in their words")
    ok(f"{name}: a limit the reader lost is shown before anything is recorded")
    d.shot(f"{name}-21-limit-found")
    d.no_overflow(f"{name} limit on some items")
    d.press("Record these terms")
    o = d.api()["chat"]["order"]
    ok(f"{name}: no schedule on offer splits the white sets", o["options"] and all(sum(white(o) in t["items"] for t in p["drops"]) <= 1 for p in o["options"]))
    expect(d.page.locator(".perm:visible")).to_contain_text("except the white cotton sets")
    d.page.locator(".perm:visible").scroll_into_view_if_needed()
    d.shot(f"{name}-22-limit-recorded")
    d.shut()
    said = d.page.locator(".g-t").inner_text()
    ok(f"{name}: the offer keeps it, and never contradicts itself", "giao đủ một lần như anh cần" in said or len(o["options"][0]["drops"]) == 1)
    d.shot(f"{name}-23-limit-offer")
    d.send()
    d.play("Ok em, nhưng giao buổi sáng thôi nha")
    d.order()
    expect(d.page.locator(".step-c")).to_contain_text("They said yes, and something more")
    expect(d.page.locator(".added")).to_contain_text("buổi sáng")
    ok(f"{name}: extra words beside a yes are shown, and there is no one-tap yes", d.page.get_by_role("button", name="Yes, they agreed").count() == 0)
    expect(d.page.locator(".step-c h3").last).to_be_in_viewport()
    ok(f"{name}: a new decision is in view even if the panel was scrolled down")
    d.shot(f"{name}-24-yes-and-more")
    d.no_overflow(f"{name} yes and more")
    d.press("It changes something")
    d.page.get_by_label("Sets another condition").check()
    d.page.get_by_label("Their words").fill("giao buổi sáng thôi")
    d.press("Record what it says")
    o = d.api()["chat"]["order"]
    ok(f"{name}: the addition becomes an open term and the offer is withdrawn", o["next"] == "vouch" and not o["can_confirm"])
    d.ctx.close()


def yes_paths(b, url):
    d = Desk(b, url)
    to_dates(d)
    d.send()
    d.play("Ok nếu xưởng không trễ")
    expect(d.page.locator(".step-c")).to_contain_text("Their yes has a condition")
    ok("a yes with a condition offers no way to record it as a yes", d.page.locator(".step-c .btn").all_inner_texts() == ["Record the condition"])
    d.shot("desktop-25-conditional-yes")
    d.ctx.close()
    d = Desk(b, url)
    to_dates(d)
    d.send()
    d.play("Ok em, hàng xịn quá, chốt nha")
    d.press("Nothing new, record the yes")
    expect(d.page.locator(".msgs")).to_contain_text("adds nothing to the offer")
    ok("a genuine yes with friendly words still takes one tap, and the words are kept", d.api()["chat"]["order"]["next"] == "fee")
    d.ctx.close()


def hand_terms(b, url):
    """Live AI off: the merchant can record a limit on some items by hand."""
    d = Desk(b, url)
    to_dates(d)
    d.play("Mấy bộ trắng cho gửi chung một chuyến nha em, đen sao cũng được")
    expect(d.page.locator(".step-c")).to_contain_text("Read this one yourself")
    d.page.get_by_label("Must come in one delivery").check()
    d.page.locator(".sub .picks button", has_text="White").click()
    expect(d.page.locator(".sub .picks button[aria-pressed=true]")).to_have_text("White L")
    d.page.wait_for_timeout(250)
    d.shot("desktop-26-hand-limit")
    d.press("Record what it says")
    o = d.api()["chat"]["order"]
    ok("a hand reading can cover some of the items", [t["lines"] for t in o["conditions"] if t["kind"] == "single"] == [[white(o)]] and all(sum(white(o) in t["items"] for t in p["drops"]) <= 1 for p in o["options"]))
    ok("a page on another site can't write", d.page.request.post(url + "/desk/api/session?fresh=true", headers={"Origin": "https://other.example"}).status == 403)
    d.ctx.close()


def layouts(b, url):
    for w, h in ((320, 640), (390, 844), (768, 1024), (1024, 768), (1280, 800)):
        d = Desk(b, url, w, h, touch=w < 700)
        d.send()
        d.next()
        d.send()
        d.next()
        d.no_overflow(f"{w}px")
        d.shot(f"width-{w}")
        d.ctx.close()
    d = Desk(b, url, query="?lang=vi")
    expect(d.page.locator(".order-h h2")).to_have_text("Đơn hàng")
    ok("Vietnamese filter tabs fit", d.page.evaluate("(() => { const t = document.querySelector('.tabs'); return t.scrollWidth <= t.clientWidth })()"))
    d.no_overflow("Vietnamese interface")
    d.shot("desktop-20-vietnamese")
    d.ctx.close()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        normal, url = serve("secondlook.desk.app:create_app", folder)
        mock, mock_url = serve("desk_mocks:browser_app", folder)
        careless, careless_url = serve("desk_mocks:careless_app", folder)
        path = shutil.which("chromium") or shutil.which("google-chrome") or p.chromium.executable_path
        b = p.chromium.launch(executable_path=path, args=["--no-sandbox"])
        try:
            for f in (desktop, drafts, offline, conditions, search):
                print(f"-- {f.__name__}")
                f(b, url)
            for w in (1440, 375):
                long_content(b, url, w)
            print("-- phone")
            phone(b, url)
            print("-- faults (scripted mock provider)")
            faults(b, mock_url)
            print("-- limits on some items, and what else is in a yes (reader misreads on purpose)")
            item_terms(b, careless_url)
            item_terms(b, careless_url, 375)
            yes_paths(b, careless_url)
            hand_terms(b, url)
            print("-- layouts")
            layouts(b, url)
            ok("no script errors in any page", not errors or print(json.dumps(errors, indent=1)))
        finally:
            b.close()
            normal.terminate()
            mock.terminate()
            careless.terminate()
    print(f"{len(passed)} checks passed")


if __name__ == "__main__":
    main()
