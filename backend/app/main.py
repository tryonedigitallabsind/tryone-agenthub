"""FastAPI application."""
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete

from . import __version__, runner
from .api import agents, auth, system, tasks, workflows
from .config import get_settings
from .db import Session, migrate
from .models import ApplicationSetting, Conversation, ExecutionLog, MemoryEntry, Tool, now
from .tools import REGISTRY, load_plugins

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def sync_tools(db) -> None:
    for tool in REGISTRY.values():
        row = db.get(Tool, tool.id)
        source = "builtin" if tool.run.__module__ == "app.tools.builtin" else "plugin"
        if row is None:  # a plugin is never trusted automatically
            row = Tool(id=tool.id, enabled=source == "builtin")
            db.add(row)
        row.name, row.description, row.source = tool.name, tool.description, source
        row.input_schema, row.output_schema = tool.input_schema, tool.output_schema
        row.permissions, row.timeout_seconds = list(tool.permissions), tool.timeout_seconds


def prune(db) -> None:
    """Applies retention settings."""
    row = db.get(ApplicationSetting, "retention")
    days = (row.value if row else {}).get("log_retention_days", 90)
    db.execute(delete(ExecutionLog).where(ExecutionLog.created_at < now() - timedelta(days=days)))
    db.execute(delete(MemoryEntry).where(MemoryEntry.expires_at < now()))
    db.execute(delete(Conversation).where(Conversation.expires_at < now()))


def startup() -> None:
    migrate()
    load_plugins(get_settings().plugins)
    with Session() as db:
        sync_tools(db)
        prune(db)
        db.commit()


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app):
        startup()
        runner.start(settings.workers)
        yield
        runner.stop()

    app = FastAPI(title="TRYONE AgentHub", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        raw = request.headers.get("host", "")
        host = (raw[1:raw.find("]")] if raw.startswith("[") else raw.split(":")[0]).lower()
        length = request.headers.get("content-length", "")
        if "*" not in settings.allowed_hosts and host not in settings.allowed_hosts:
            response = JSONResponse({"detail": "Unknown host name. See AGENTHUB_ALLOWED_HOSTS."}, 400)
        elif request.method in ("POST", "PUT", "PATCH") and (
                not length.isdigit() or int(length) > (settings.max_upload_mb + 1) * 1024 * 1024):
            response = JSONResponse({"detail": "The request is too large or has no length."}, 413)
        else:
            response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    for router in (auth.router, agents.router, workflows.router, tasks.router, system.router):
        app.include_router(router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    if settings.static_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, 404)
            logo = settings.static_dir / "logo.webp"
            return FileResponse(logo if path == "logo.webp" else settings.static_dir / "index.html")

    return app


app = create_app()
