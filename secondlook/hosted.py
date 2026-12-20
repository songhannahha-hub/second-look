"""One HTTPS origin. Immutable inventory is shared, SQLite state is per browser."""
import os
import secrets
import time
from functools import lru_cache

from starlette.middleware.exceptions import ExceptionMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse
from starlette.staticfiles import StaticFiles

from .api import WEB, create_app
from .capacity import Inventory

MAX_BYTES = 32 * 1024
COOKIE = "__Host-desk"
STATIC_HEADERS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
    ),
}


class DemoInventory(Inventory):
    """Only the immutable mini Parquet query results are shared across sessions."""

    def __init__(self):
        super().__init__("mini")
        self._cached_rows = lru_cache(maxsize=256)(super()._rows)

    def _rows(self, sql, args):
        # Capacity subtracts per-session holds AFTER this lookup.
        return list(self._cached_rows(sql, tuple(args)))


class Demo:
    def __init__(self, host):
        if not host or any(c in host for c in "*/:@ "):
            raise ValueError("Set DEMO_HOST to the exact public hostname")
        self.host = host
        self.sessions = {}
        self.inventory = DemoInventory()
        self.assets = ExceptionMiddleware(StaticFiles(directory=WEB))
        self.compressed = GZipMiddleware(self.serve, minimum_size=1024, compresslevel=5)

    async def __call__(self, scope, receive, send):
        async def secure(message):
            if message["type"] == "http.response.start":
                headers = message["headers"]
                headers.extend((k.lower().encode(), v.encode()) for k, v in STATIC_HEADERS.items())
                if scope["path"].startswith("/web/") and message["status"] in (200, 304):
                    cache = b"public, max-age=604800" if scope["path"].endswith(".woff2") else b"no-cache"
                else:
                    cache = b"private, no-store"
                headers.append((b"cache-control", cache))
            await send(message)

        await self.compressed(scope, receive, secure)

    async def serve(self, scope, receive, send):
        request = Request(scope, receive)
        path = scope["path"]

        def reject(message, code):
            return PlainTextResponse(message, status_code=code)(scope, receive, send)

        read = request.method in ("GET", "HEAD")
        if read and path == "/health":
            return await reject("ready", 200)
        if request.url.hostname != self.host:
            return await reject("Unknown host", 400)
        if read and path.startswith("/web/"):
            return await self.assets({**scope, "path": path[4:]}, receive, send)
        if not read and request.headers.get("origin") != "https://" + self.host:
            return await reject("Cross-site write refused", 403)

        now = time.monotonic()
        for k, item in list(self.sessions.items()):
            ttl = 1800 if item["app"] else 90
            if now - item["start"] > ttl and not item["active"]:
                del self.sessions[k]
                if item["app"]:
                    item["app"].state.box.db.close()

        key = request.cookies.get(COOKIE)
        if read and path == "/":
            page = FileResponse(WEB / "index.html")
            if key not in self.sessions or self.sessions[key]["count"] >= 600:
                # Ordinary link previews should never allocate a database.
                if len(self.sessions) >= 256:
                    return await reject("Demo busy. Try later.", 503)
                key = secrets.token_urlsafe(32)
                self.sessions[key] = dict(start=now, active=0, count=0, app=None)
                page.set_cookie(COOKIE, key, secure=True, httponly=True, samesite="strict", max_age=1800)
            return await page(scope, receive, send)
        if key not in self.sessions:
            return await reject("Session expired. Reload the desk.", 401)
        if not path.startswith("/api/"):
            return await reject("Not found", 404)
        session = self.sessions[key]
        if session["count"] >= 600 or session["active"] >= 6:
            return await reject("Session limit reached. Reload the desk.", 429)
        session["count"] += 1
        if not session["app"]:
            if sum(s["app"] is not None for s in self.sessions.values()) >= 24:
                return await reject("Demo busy. Try later.", 503)
            session["app"] = create_app(":memory:", "mini", demo_host=self.host, inventory=self.inventory)
        session["active"] += 1
        try:
            if not read:
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_BYTES:
                        return await reject("Message too large", 413)
                    body.extend(chunk)

                async def buffered():
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

            await session["app"](scope, receive if read else buffered, send)
        finally:
            session["active"] -= 1


def factory():
    return Demo(os.environ.get("DEMO_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME"))
