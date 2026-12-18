"""Single-process offline demo behind an HTTPS reverse proxy."""
import secrets
import time
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from .api import create_app


class Demo:
    def __init__(self, host):
        if not host or "*" in host:
            raise ValueError("Set DEMO_HOST to the exact public hostname")
        self.host = host
        self.sessions = {}

    async def __call__(self, scope, receive, send):
        request = Request(scope)
        def reject(message, code):
            return PlainTextResponse(message, status_code=code)(scope, receive, send)

        if request.url.hostname != self.host:
            return await reject("Unknown host", 400)
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("origin") != "https://" + self.host:
                return await reject("Cross-site write refused", 403)
        if request.url.path == "/health":
            return await reject("ready", 200)
        now = time.monotonic()
        for k, item in list(self.sessions.items()):
            if now - item["start"] > 1800 and not item["active"]:
                del self.sessions[k]
                item["app"].state.box.db.close()
        key = request.cookies.get("__Host-desk")
        fresh = key not in self.sessions
        if fresh:
            if request.url.path != "/":
                return await reject("Session expired. Reload the desk.", 401)
            if len(self.sessions) >= 24:
                return await reject("Demo busy. Try later.", 503)
            key = secrets.token_urlsafe(32)
            self.sessions[key] = dict(start=now, active=0, count=0,
                                      app=create_app(":memory:", "mini", demo_host=self.host))
        session = self.sessions[key]
        session["count"] += 1
        if session["count"] > 600:
            return await reject("Session limit reached.", 429)

        async def forward(message):
            if message["type"] == "http.response.start":
                headers = message["headers"]
                headers.extend([(b"cache-control", b"private, no-store"), (b"x-frame-options", b"DENY")])
                if fresh:
                    headers.append((b"set-cookie", f"__Host-desk={key}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=1800".encode()))
            await send(message)

        session["active"] += 1
        try:
            await session["app"](scope, receive, forward)
        finally:
            session["active"] -= 1


def factory():
    import os
    return Demo(os.environ["DEMO_HOST"])
