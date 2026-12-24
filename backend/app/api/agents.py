from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from ..models import (Agent, AgentConfiguration, AgentTool, Conversation, ModelConfiguration, Task, Tool, User)
from ..schemas import AgentIn
from ..security import audit, current_user, get_db

router = APIRouter(prefix="/api/agents", tags=["agents"])
CONFIG_FIELDS = ("output_template", "max_steps", "max_seconds", "memory_enabled", "remember_history",
                 "retention_days", "model_id")


def owned(db, user: User, agent_id: int) -> Agent:
    agent = db.get(Agent, agent_id)
    if agent is None or agent.user_id != user.id:
        raise HTTPException(404, "Agent not found")
    return agent


def view(agent: Agent) -> dict:
    config = agent.config
    return {"id": agent.id, "name": agent.name, "role": agent.role, "instructions": agent.instructions,
            "capabilities": agent.capabilities, "mode": agent.mode, "active": agent.active,
            "tools": [{"tool_id": t.tool_id, "require_approval": t.require_approval} for t in agent.tools],
            "playbook": config.playbook, "updated_at": agent.updated_at,
            **{f: getattr(config, f) for f in CONFIG_FIELDS}}


def _apply(db, user: User, agent: Agent, data: AgentIn) -> None:
    clash = db.scalar(select(Agent).where(Agent.user_id == user.id, func.lower(Agent.name) == data.name.lower(),
                                          Agent.id != (agent.id or 0)))
    if clash:
        raise HTTPException(409, "You already have an agent with this name.")
    granted = {g.tool_id: g.require_approval for g in data.tools}
    unknown = [t for t in granted if db.get(Tool, t) is None]
    if unknown:
        raise HTTPException(422, f"Unknown tool: {unknown[0]}")
    for number, step in enumerate(data.playbook, 1):
        if step.tool not in granted:
            raise HTTPException(422, f"Step {number} uses '{step.tool}', which is not assigned to this agent.")
    if data.model_id and db.get(ModelConfiguration, data.model_id) is None:
        raise HTTPException(422, "That model configuration does not exist.")
    for field in ("name", "role", "instructions", "capabilities", "mode", "active"):
        setattr(agent, field, getattr(data, field))
    if agent.config is None:
        agent.config = AgentConfiguration()
    agent.config.playbook = [s.model_dump() for s in data.playbook]
    for field in CONFIG_FIELDS:
        setattr(agent.config, field, getattr(data, field))
    keep = {t.tool_id: t for t in agent.tools}
    agent.tools = [keep.get(tool_id) or AgentTool(tool_id=tool_id) for tool_id in granted]
    for link in agent.tools:
        link.require_approval = granted[link.tool_id]


@router.get("")
def index(db=Depends(get_db), user: User = Depends(current_user)):
    return [view(a) for a in db.scalars(select(Agent).where(Agent.user_id == user.id).order_by(Agent.id)).unique()]


@router.post("", status_code=201)
def create(data: AgentIn, db=Depends(get_db), user: User = Depends(current_user)):
    agent = Agent(user_id=user.id, tools=[])
    _apply(db, user, agent, data)
    db.add(agent)
    audit(db, user, "agent.create", data.name)
    db.commit()
    return view(agent)


@router.get("/{agent_id}")
def show(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    return view(owned(db, user, agent_id))


@router.put("/{agent_id}")
def update(agent_id: int, data: AgentIn, db=Depends(get_db), user: User = Depends(current_user)):
    agent = owned(db, user, agent_id)
    _apply(db, user, agent, data)
    audit(db, user, "agent.update", f"{agent.name}; tools: {', '.join(t.tool_id for t in agent.tools)}")
    db.commit()
    return view(agent)


@router.post("/{agent_id}/activate")
def activate(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    return _toggle(db, user, agent_id, True)


@router.post("/{agent_id}/deactivate")
def deactivate(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    return _toggle(db, user, agent_id, False)


def _toggle(db, user, agent_id, active):
    agent = owned(db, user, agent_id)
    agent.active = active
    audit(db, user, "agent.activate" if active else "agent.deactivate", agent.name)
    db.commit()
    return view(agent)


@router.post("/{agent_id}/duplicate", status_code=201)
def duplicate(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    source = view(owned(db, user, agent_id))
    names = {n.lower() for n in db.scalars(select(Agent.name).where(Agent.user_id == user.id))}
    name, number = f"{source['name']} copy"[:80], 2
    while name.lower() in names:
        name, number = f"{source['name']} copy {number}"[:80], number + 1
    data = AgentIn(**{k: source[k] for k in AgentIn.model_fields if k != "name"}, name=name)
    return create(data, db, user)


@router.delete("/{agent_id}")
def destroy(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    agent = owned(db, user, agent_id)
    if db.scalar(select(Task.id).where(Task.agent_id == agent.id,
                                       Task.status.in_(("queued", "running", "waiting_approval"))).limit(1)):
        raise HTTPException(409, "This agent has unfinished tasks. Cancel them first.")
    audit(db, user, "agent.delete", agent.name)
    db.delete(agent)
    db.commit()
    return {"ok": True}


@router.get("/{agent_id}/history")
def history(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    agent = owned(db, user, agent_id)
    tasks = db.scalars(select(Task).where(Task.user_id == user.id, Task.agent_id == agent.id)
                       .order_by(Task.id.desc()).limit(50))
    chats = db.scalars(select(Conversation).where(Conversation.user_id == user.id, Conversation.agent_id == agent.id)
                       .order_by(Conversation.id.desc()).limit(50))
    return {"tasks": [{"id": t.id, "title": t.title, "status": t.status, "created_at": t.created_at} for t in tasks],
            "conversations": [{"id": c.id, "message": c.message, "reply": c.reply, "created_at": c.created_at}
                              for c in chats]}


@router.delete("/{agent_id}/history")
def clear_history(agent_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    agent = owned(db, user, agent_id)
    for row in db.scalars(select(Conversation).where(Conversation.user_id == user.id,
                                                     Conversation.agent_id == agent.id)):
        db.delete(row)
    audit(db, user, "agent.history.clear", agent.name)
    db.commit()
    return {"ok": True}
