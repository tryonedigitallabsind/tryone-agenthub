from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ..engine import topological_order
from ..models import Agent, Task, User, Workflow, WorkflowConnection, WorkflowNode
from ..schemas import WorkflowIn
from ..security import audit, current_user, get_db
from ..templating import OPERATORS
from ..tools import REGISTRY

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


def owned(db, user, workflow_id: int) -> Workflow:
    flow = db.get(Workflow, workflow_id)
    if flow is None or flow.user_id != user.id:
        raise HTTPException(404, "Workflow not found")
    return flow


def view(flow: Workflow) -> dict:
    return {"id": flow.id, "name": flow.name, "description": flow.description, "max_steps": flow.max_steps,
            "max_seconds": flow.max_seconds, "updated_at": flow.updated_at,
            "nodes": [{f: getattr(n, f) for f in ("key", "type", "label", "settings", "x", "y")} for n in flow.nodes],
            "connections": [{f: getattr(c, f) for f in ("source", "target", "branch")} for c in flow.connections]}


def _validate(db, user, data: WorkflowIn) -> None:
    keys = [n.key for n in data.nodes]
    if len(keys) != len(set(keys)):
        raise HTTPException(422, "Node names must be unique.")
    try:
        topological_order(keys, [(c.source, c.target) for c in data.connections])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    types = {n.key: n.type for n in data.nodes}
    for c in data.connections:
        if c.branch and types[c.source] != "condition":
            raise HTTPException(422, "Only a condition has true and false connections.")
    for node in data.nodes:
        name = node.label or node.key
        if node.type == "tool" and node.settings.get("tool") not in REGISTRY:
            raise HTTPException(422, f"Node '{name}': choose a tool.")
        if node.type == "tool" and node.settings.get("tool") == "handoff":
            raise HTTPException(422, f"Node '{name}': use an agent node instead of handoff.")
        if node.type == "condition" and node.settings.get("op") not in OPERATORS:
            raise HTTPException(422, f"Node '{name}': choose a comparison.")
        if node.type == "agent":
            agent = db.get(Agent, node.settings.get("agent_id") or 0)
            if agent is None or agent.user_id != user.id:
                raise HTTPException(422, f"Node '{name}': choose an agent.")


def _apply(flow: Workflow, data: WorkflowIn) -> None:
    for field in ("name", "description", "max_steps", "max_seconds"):
        setattr(flow, field, getattr(data, field))
    flow.nodes = [WorkflowNode(**n.model_dump()) for n in data.nodes]
    flow.connections = [WorkflowConnection(**c.model_dump()) for c in data.connections]


@router.get("")
def index(db=Depends(get_db), user: User = Depends(current_user)):
    return [view(f) for f in db.scalars(select(Workflow).where(Workflow.user_id == user.id).order_by(Workflow.id))]


@router.post("", status_code=201)
def create(data: WorkflowIn, db=Depends(get_db), user: User = Depends(current_user)):
    _validate(db, user, data)
    flow = Workflow(user_id=user.id)
    _apply(flow, data)
    db.add(flow)
    audit(db, user, "workflow.create", data.name)
    db.commit()
    return view(flow)


@router.get("/{workflow_id}")
def show(workflow_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    return view(owned(db, user, workflow_id))


@router.put("/{workflow_id}")
def update(workflow_id: int, data: WorkflowIn, db=Depends(get_db), user: User = Depends(current_user)):
    flow = owned(db, user, workflow_id)
    _validate(db, user, data)
    flow.nodes, flow.connections = [], []
    db.flush()  # remove the old rows before adding rows with the same node names
    _apply(flow, data)
    audit(db, user, "workflow.update", flow.name)
    db.commit()
    return view(flow)


@router.delete("/{workflow_id}")
def destroy(workflow_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    flow = owned(db, user, workflow_id)
    if db.scalar(select(Task.id).where(Task.workflow_id == flow.id,
                                       Task.status.in_(("queued", "running", "waiting_approval"))).limit(1)):
        raise HTTPException(409, "This workflow has unfinished tasks. Cancel them first.")
    audit(db, user, "workflow.delete", flow.name)
    db.delete(flow)
    db.commit()
    return {"ok": True}
