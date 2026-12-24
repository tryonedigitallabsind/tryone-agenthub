"""Tools, memory, files, models, dashboard, logs, settings and backup."""
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select

from .. import files, ollama, redact
from ..config import get_settings
from ..models import (Agent, ApplicationSetting, Approval, AuditLog, Conversation, ExecutionLog, MemoryEntry,
                      ModelConfiguration, Task, Tool, User, Workflow, now)
from ..schemas import FileIn, MemoryIn, ModelIn, RetentionIn, ToolRun, ToolToggle
from ..security import admin_user, audit, current_user, get_db, interactive_user
from ..tools import REGISTRY, ToolContext, ToolError
from . import agents, workflows

router = APIRouter(prefix="/api")

# Tools a person can try from the registry screen: they change nothing and send nothing outside.
TRIABLE = {"calculator", "datetime", "text_format", "json_parse", "extract_data", "doc_search", "csv_read",
           "file_read"}


def tool_view(row: Tool) -> dict:
    return {f: getattr(row, f) for f in ("id", "name", "description", "input_schema", "output_schema",
                                         "permissions", "timeout_seconds", "source", "enabled")} | {
        "triable": row.id in TRIABLE, "loaded": row.id in REGISTRY}


@router.get("/tools", tags=["tools"])
def tools(db=Depends(get_db), user: User = Depends(current_user)):
    return [tool_view(t) for t in db.scalars(select(Tool).order_by(Tool.id))]


@router.patch("/tools/{tool_id}", tags=["tools"])
def toggle_tool(tool_id: str, data: ToolToggle, db=Depends(get_db), user: User = Depends(admin_user)):
    row = db.get(Tool, tool_id)
    if row is None:
        raise HTTPException(404, "Tool not found")
    row.enabled = data.enabled
    audit(db, user, "tool.enable" if data.enabled else "tool.disable", tool_id)
    db.commit()
    return tool_view(row)


@router.post("/tools/{tool_id}/run", tags=["tools"])
def run_tool(tool_id: str, data: ToolRun, db=Depends(get_db), user: User = Depends(current_user)):
    row, tool = db.get(Tool, tool_id), REGISTRY.get(tool_id)
    if row is None or tool is None:
        raise HTTPException(404, "Tool not found")
    if tool_id not in TRIABLE or not row.enabled:
        raise HTTPException(409, "This tool can only run inside a task.")
    try:
        tool.validate(data.args)
        output = tool.run(data.args, ToolContext(db, user.id, None, 0))
    except (ToolError, ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)[:300]) from exc
    audit(db, user, "tool.try", tool_id)
    db.commit()
    return {"output": output}


# ---- memory ----------------------------------------------------------------
def memory_view(m: MemoryEntry) -> dict:
    return {f: getattr(m, f) for f in ("id", "agent_id", "kind", "key", "content", "expires_at", "updated_at")}


def own_memory(db, user, entry_id: int) -> MemoryEntry:
    entry = db.get(MemoryEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(404, "Memory not found")
    return entry


def _fill(db, user, entry: MemoryEntry, data: MemoryIn) -> None:
    if data.agent_id:
        agents.owned(db, user, data.agent_id)
    if redact.looks_sensitive(f"{data.key}: {data.content}"):
        raise HTTPException(422, "This looks like a password, key or card number, so it was not saved.")
    entry.agent_id, entry.key, entry.content = data.agent_id, data.key, data.content
    entry.expires_at = now() + timedelta(days=data.expires_days) if data.expires_days else None


@router.get("/memory", tags=["memory"])
def memory(q: str = "", agent_id: int | None = None, db=Depends(get_db), user: User = Depends(current_user)):
    query = select(MemoryEntry).where(MemoryEntry.user_id == user.id,
                                      MemoryEntry.expires_at.is_(None) | (MemoryEntry.expires_at > now()))
    if agent_id is not None:
        query = query.where(MemoryEntry.agent_id == agent_id)
    if q:
        query = query.where(MemoryEntry.key.icontains(q, autoescape=True)
                            | MemoryEntry.content.icontains(q, autoescape=True))
    return [memory_view(m) for m in db.scalars(query.order_by(MemoryEntry.updated_at.desc()).limit(500))]


@router.post("/memory", status_code=201, tags=["memory"])
def add_memory(data: MemoryIn, db=Depends(get_db), user: User = Depends(current_user)):
    entry = MemoryEntry(user_id=user.id)
    _fill(db, user, entry, data)
    db.add(entry)
    audit(db, user, "memory.create", data.key)
    db.commit()
    return memory_view(entry)


@router.put("/memory/{entry_id}", tags=["memory"])
def edit_memory(entry_id: int, data: MemoryIn, db=Depends(get_db), user: User = Depends(current_user)):
    entry = own_memory(db, user, entry_id)
    _fill(db, user, entry, data)
    audit(db, user, "memory.update", data.key)
    db.commit()
    return memory_view(entry)


@router.delete("/memory/{entry_id}", tags=["memory"])
def delete_memory(entry_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    entry = own_memory(db, user, entry_id)
    audit(db, user, "memory.delete", entry.key)
    db.delete(entry)
    db.commit()
    return {"ok": True}


# ---- approved folder -------------------------------------------------------
@router.get("/files", tags=["files"])
def list_files(user: User = Depends(current_user)):
    return files.listing(user.id)


@router.post("/files", status_code=201, tags=["files"])
def add_file(data: FileIn, db=Depends(get_db), user: User = Depends(current_user)):
    try:
        path = files.resolve(user.id, data.name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    limit = get_settings().max_upload_mb
    if len(data.content.encode()) > limit * 1024 * 1024:
        raise HTTPException(413, f"Files can be at most {limit} MB.")
    if len(files.listing(user.id)) >= 200 and not path.exists():
        raise HTTPException(409, "The folder is full (200 files).")
    path.write_text(data.content, "utf-8")
    audit(db, user, "file.save", data.name)
    db.commit()
    return {"name": path.name}


@router.delete("/files/{name}", tags=["files"])
def remove_file(name: str, db=Depends(get_db), user: User = Depends(current_user)):
    try:
        path = files.resolve(user.id, name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not path.is_file():
        raise HTTPException(404, "File not found")
    path.unlink()
    audit(db, user, "file.delete", name)
    db.commit()
    return {"ok": True}


# ---- local models ----------------------------------------------------------
def model_view(m: ModelConfiguration) -> dict:
    return {f: getattr(m, f) for f in ("id", "name", "provider", "base_url", "model", "temperature",
                                       "max_tokens", "timeout_seconds")}


@router.get("/models", tags=["models"])
def models(db=Depends(get_db), user: User = Depends(current_user)):
    return {"default_url": get_settings().ollama_url,
            "items": [model_view(m) for m in db.scalars(select(ModelConfiguration).order_by(ModelConfiguration.id))]}


@router.get("/models/status", tags=["models"])
def model_status(model_id: int | None = None, db=Depends(get_db), user: User = Depends(current_user)):
    row = db.get(ModelConfiguration, model_id) if model_id else None
    url = row.base_url if row else get_settings().ollama_url
    return ollama.status(url) | {"base_url": url}


@router.post("/models", status_code=201, tags=["models"])
def add_model(data: ModelIn, db=Depends(get_db), user: User = Depends(admin_user)):
    if db.scalar(select(ModelConfiguration).where(ModelConfiguration.name == data.name)):
        raise HTTPException(409, "That name is already used.")
    row = ModelConfiguration(**data.model_dump())
    db.add(row)
    audit(db, user, "model.create", f"{data.name} at {data.base_url}")
    db.commit()
    return model_view(row)


@router.delete("/models/{model_id}", tags=["models"])
def delete_model(model_id: int, db=Depends(get_db), user: User = Depends(admin_user)):
    row = db.get(ModelConfiguration, model_id)
    if row is None:
        raise HTTPException(404, "Not found")
    audit(db, user, "model.delete", row.name)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---- monitoring ------------------------------------------------------------
@router.get("/dashboard", tags=["monitoring"])
def dashboard(db=Depends(get_db), user: User = Depends(current_user)):
    mine = lambda model, *where: db.scalar(
        select(func.count()).select_from(model).where(model.user_id == user.id, *where))
    by_status = dict(db.execute(select(Task.status, func.count()).where(Task.user_id == user.id)
                                .group_by(Task.status)).all())
    usage = db.execute(select(ExecutionLog.tool_id, func.count()).where(ExecutionLog.user_id == user.id)
                       .group_by(ExecutionLog.tool_id).order_by(func.count().desc()).limit(10)).all()
    activity = db.execute(select(Agent.name, func.count()).join(ExecutionLog, ExecutionLog.agent_id == Agent.id)
                          .where(Agent.user_id == user.id).group_by(Agent.id)
                          .order_by(func.count().desc()).limit(10)).all()
    average = db.scalar(select(func.avg(Task.active_seconds)).where(Task.user_id == user.id,
                                                                    Task.status == "completed"))
    recent = db.scalars(select(Task).where(Task.user_id == user.id).order_by(Task.id.desc()).limit(8))
    return {"agents": mine(Agent), "active_agents": mine(Agent, Agent.active.is_(True)),
            "workflows": mine(Workflow), "tasks": sum(by_status.values()), "by_status": by_status,
            "pending_approvals": mine(Approval, Approval.status == "pending"),
            "average_seconds": round(average or 0, 2),
            "tool_usage": [{"name": n, "count": c} for n, c in usage],
            "agent_activity": [{"name": n, "count": c} for n, c in activity],
            "recent": [{"id": t.id, "title": t.title, "status": t.status, "created_at": t.created_at,
                        "duration_seconds": round(t.active_seconds, 2)} for t in recent]}


def log_view(entry: ExecutionLog) -> dict:
    return {f: getattr(entry, f) for f in ("id", "task_id", "agent_id", "step", "tool_id", "input_summary",
                                           "output_summary", "status", "error", "created_at")}


@router.get("/logs", tags=["monitoring"])
def logs(task_id: int | None = None, db=Depends(get_db), user: User = Depends(current_user)):
    query = select(ExecutionLog).where(ExecutionLog.user_id == user.id)
    if task_id:
        query = query.where(ExecutionLog.task_id == task_id)
    return [log_view(e) for e in db.scalars(query.order_by(ExecutionLog.id.desc()).limit(200))]


@router.get("/audit", tags=["monitoring"])
def audit_trail(db=Depends(get_db), user: User = Depends(current_user)):
    query = select(AuditLog)
    if not user.is_admin:
        query = query.where(AuditLog.user_id == user.id)
    return [{f: getattr(a, f) for f in ("id", "username", "action", "detail", "created_at")}
            for a in db.scalars(query.order_by(AuditLog.id.desc()).limit(200))]


# ---- retention and backup --------------------------------------------------
@router.get("/settings", tags=["settings"])
def read_settings(db=Depends(get_db), user: User = Depends(current_user)):
    row = db.get(ApplicationSetting, "retention")
    settings = get_settings()
    return {"log_retention_days": (row.value if row else {}).get("log_retention_days", 90),
            "allowed_hosts": settings.allowed_hosts, "allowed_private_hosts": settings.allowed_private_hosts,
            "registration_open": settings.allow_registration, "plugins": settings.plugins}


@router.put("/settings/retention", tags=["settings"])
def set_retention(data: RetentionIn, db=Depends(get_db), user: User = Depends(admin_user)):
    row = db.get(ApplicationSetting, "retention") or ApplicationSetting(key="retention", value={})
    row.value = {"log_retention_days": data.log_retention_days}
    db.add(row)
    audit(db, user, "settings.retention", str(data.log_retention_days))
    db.commit()
    return row.value


@router.get("/export", tags=["backup"])
def export(db=Depends(get_db), user: User = Depends(interactive_user)):
    data = {"agenthub_export": 1,
            "agents": [agents.view(a) for a in db.scalars(select(Agent).where(Agent.user_id == user.id)).unique()],
            "workflows": workflows.index(db, user),
            "memory": [memory_view(m) for m in db.scalars(select(MemoryEntry).where(MemoryEntry.user_id == user.id))],
            "conversations": [{f: getattr(c, f) for f in ("agent_id", "message", "reply", "created_at")}
                              for c in db.scalars(select(Conversation).where(Conversation.user_id == user.id))]}
    audit(db, user, "backup.export")
    db.commit()
    return Response(json.dumps(data, default=str, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="agenthub-backup.json"'})
