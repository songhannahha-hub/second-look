"""Run from root with python -m audit.commerce.run. Expected gaps exit 1."""
import json
import os
import re
import shutil
import socket
import threading
import time
from pathlib import Path

os.environ["SECOND_LOOK_LIVE"] = "0"
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from secondlook.api import create_app

cases = json.loads(Path(__file__).with_name("cases.json").read_text())
fixtures = {c["id"]: c for c in cases}
card = {"style": "LB-0000", "size": "M"}


def browser():
    # Bind an ephemeral loopback port and never reset an operator's server.
    server = uvicorn.Server(uvicorn.Config(create_app(":memory:", "mini"), log_level="error"))
    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1", 0))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(.05)
            b = pw.chromium.launch(executable_path=shutil.which("chromium") or pw.chromium.executable_path)
            page = b.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}")
            page.wait_for_selector(".act h1")
            page.fill("#text", fixtures["F14"]["text"])
            page.locator(".ticket", has_text="T01").first.click()
            expect(page.locator(".ticket[aria-current=true]")).to_contain_text("T01", timeout=30000)
            draft = page.input_value("#text")

            def search(query, needle):
                page.fill("#search", query)
                return needle in page.inner_text("#items")

            assert search("khai trương", "T01")
            accent = search(fixtures["F15"]["text"], "T01")
            page.fill("#search", "")
            later = fixtures["F16"]["text"]
            page.fill("#text", later)
            page.click('#compose button:text-is("Add")')
            expect(page.locator("#messages")).to_contain_text(later, timeout=30000)
            found = search(later, "T01")
            page.fill("#search", "")
            page.click("#new-open")
            new = fixtures["F16"]["new"]
            page.fill("#new-text", "10 packs " + new)
            page.click("#new-form button.primary")
            expect(page.locator("#messages")).to_contain_text(new, timeout=30000)
            indexed = search(new, page.input_value("#example"))
            page.fill("#search", "")
            page.click("#new-open")
            page.fill("#new-text", fixtures["F01"]["text"])
            page.click("#new-form button.primary")
            expect(page.locator("#messages")).to_contain_text(fixtures["F01"]["text"], timeout=30000)
            print("F01 UI", page.inner_text("#summary"), page.inner_text(".act h1"))
            b.close()
            return {"F14": {"other_draft": draft}, "F15": {"T01": accent},
                    "F16": {"later": found, "new": indexed}}
        finally:
            server.should_exit = True
            worker.join(5)


def observe(client, c, paths):
    def post(url, **body):
        r = client.post(url, json=body)
        r.raise_for_status()
        return r.json()

    if "after" in c:
        path = paths[c["after"]]
    else:
        initial = "I need 60 packs." if c.get("seed") else c.get("start", c.get("text"))
        path = "/api/cases/" + post("/api/cases", card=card, text=initial)["case_id"]
    paths[c["id"]] = path
    if c.get("closed"):
        client.put(path + "/situation", json={"transfer": "closed"}).raise_for_status()
        assert client.get(path).json()["decision"]["action"] == "ask_delivery"
    if c.get("approve"):
        token = client.get(path).json()["token"]
        approval = post(path + "/approve", reader="rules", policy="outcome_aware",
                        approver="fixture", token=token)
    for key, role in (("po", "signed_po"), ("sales", "sales"), ("text", "buyer")):
        if key in c and (key != "text" or any(k in c for k in ("after", "seed", "start"))):
            post(path + "/messages", role=role, text=c[key])
    result = {}
    if c.get("approve"):
        response = client.post("/api/apply", json={**approval, "idempotency_key": "probe"})
        result["apply"] = response.json().get("code") if response.status_code == 409 else response.status_code
    view = client.get(path).json()
    d = view["decision"]
    draft = d["draft"] or {}
    reply = draft.get("text", "") if draft.get("to") == "buyer" else ""
    result.update(d)
    result.update(d["extraction"])
    result.update(hold=view["hold"], reply=reply,
                  no_amount=bool(reply) and not re.search(r"\d", reply))
    if c["id"] == "F05":
        independent = observe(client, {"id": "split_control", "seed": True, "text": c["text"]}, {})
        result["independent_receipt"] = independent["receipt"]
    return result


def main():
    failures = []
    ui = browser()
    paths = {}
    with TestClient(create_app(":memory:", "mini")) as client:
        for c in cases:
            key = c["id"]
            result = ui[key] if "ui" in c else observe(client, c, paths)
            actual = {k: result.get(k, "<missing>") for k in c["expect"]}
            wrong = [k for k, v in c["expect"].items()
                     if not (v in actual[k].lower() if k == "reply" else actual[k] == v)]
            if wrong:
                failures.append(key)
            print(key, result.get("action", ""), result.get("can_approve", ""), actual, wrong or "PASS")
    print("Failed:", failures)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
