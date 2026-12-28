"""Refuse writes that another website's page tries to make through someone's browser."""

import os
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse

SAFE = ("GET", "HEAD", "OPTIONS")


def allowed(request):
    """The page's own address, plus addresses the operator names for a preview proxy."""
    named = [x.strip().rstrip("/") for x in os.getenv("SL_DESK_ORIGINS", "").split(",") if x.strip()]
    if host := os.getenv("CODEX_PREVIEW_HOST"):
        named.append(f"https://{host}")
    origin = request.headers.get("origin")
    if origin is None:
        # Browsers send Origin with every cross-site write. Tools such as curl send neither header.
        return request.headers.get("sec-fetch-site", "none") in ("same-origin", "none")
    if origin.rstrip("/") in named:
        return True
    # "null" comes from sandboxed or local files, and has no host to match.
    return bool(urlsplit(origin).netloc) and urlsplit(origin).netloc == request.headers.get("host")


def same_origin(app, prefix):
    @app.middleware("http")
    async def guard(request, call_next):
        if request.method not in SAFE and request.url.path.startswith(prefix) and not allowed(request):
            return JSONResponse({"code": "foreign_origin"}, 403)
        return await call_next(request)
