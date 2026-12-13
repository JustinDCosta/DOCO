"""Application entry point."""
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from . import db, worker
from .ai import service as ai_service
from .api import ai, auth, documents, scan, storage
from .backup import disk
from .config import config


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Before anything is created: a blank library would offer the admin account
    # to whoever visits first.
    if config.require_marker and not disk.available(config.data_dir):
        raise RuntimeError(
            f"No {disk.MARKER} in {config.data_dir}, so the library disk is probably not mounted. "
            "Not starting. For a new install run ./scripts/deploy.sh --init.")
    db.init()
    ai_service.seed_from_environment()
    if config.worker:
        worker.start()
    yield
    worker.stop()


app = FastAPI(title="DOCO", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(scan.router)
app.include_router(storage.router)
app.include_router(ai.router)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Cookies are SameSite=Lax; refusing foreign origins covers the rest.
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin != "null":
            hosts = {request.headers.get("host"), request.headers.get("x-forwarded-host"),
                     urlsplit(config.public_url).netloc}
            if urlsplit(origin).netloc not in hosts:
                return JSONResponse({"detail": "Request from another site refused."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/api/health")
def health():
    db.one("SELECT 1")
    return {"ok": True}


@app.get("/{path:path}", include_in_schema=False)
def web(path: str):
    """Serve the built web app; unknown paths get the app shell."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, 404)
    target = (config.web_dir / path).resolve()
    if path and target.is_file() and target.is_relative_to(config.web_dir):
        immutable = path.startswith("assets/")
        return FileResponse(target, headers={
            "Cache-Control": "public, max-age=31536000, immutable" if immutable else "no-cache"})
    index = config.web_dir / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "The web app isn't built yet."}, 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
