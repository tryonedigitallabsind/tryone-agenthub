from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update

from .. import redact, runner
from ..models import Approval, Task, TaskStep, User, now
from ..schemas import Decision, TaskIn
from ..security import audit, current_user, get_db, interactive_user
from .agents import owned
from .workflows import owned as owned_workflow

router = APIRouter(prefix="/api", tags=["tasks"])
FINISHED = ("completed", "failed", "cancelled")


def own_task(db, user, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.user_id != user.id:
        raise HTTPException(404, "Task not found")
    return task


def view(task: Task) -> dict:
    return {f: getattr(task, f) for f in (
        "id", "title", "agent_id", "workflow_id", "parent_id", "input", "output", "status", "error",
        "created_at", "started_at", "finished_at")} | {"duration_seconds": round(task.active_seconds, 2)}


def submit(db, user: User, data: TaskIn) -> Task:
    if bool(data.agent_id) == bool(data.workflow_id):
        raise HTTPException(422, "Choose either an agent or a workflow.")
    if len(str(data.input)) > 200_000:
        raise HTTPException(413, "The input is too large.")
    if data.agent_id:
        target = owned(db, user, data.agent_id)
        if not target.active:
            raise HTTPException(409, "This agent is deactivated.")
    else:
        target = owned_workflow(db, user, data.workflow_id)
        if not target.nodes:
            raise HTTPException(409, "This workflow has no nodes.")
    task = Task(user_id=user.id, agent_id=data.agent_id, workflow_id=data.workflow_id,
                title=data.title or f"{target.name}", input=data.input)
    db.add(task)
    audit(db, user, "task.create", task.title)
    db.commit()
    runner.wake()
    return task


@router.get("/tasks")
def index(status: str = "", limit: int = 50, db=Depends(get_db), user: User = Depends(current_user)):
    query = select(Task).where(Task.user_id == user.id)
    if status:
        query = query.where(Task.status == status)
    return [view(t) for t in db.scalars(query.order_by(Task.id.desc()).limit(max(1, min(limit, 200))))]


@router.post("/tasks", status_code=202)
def create(data: TaskIn, db=Depends(get_db), user: User = Depends(current_user)):
    return view(submit(db, user, data))


@router.get("/tasks/{task_id}")
def show(task_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    task = own_task(db, user, task_id)
    steps = db.scalars(select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.number))
    approvals = db.scalars(select(Approval).where(Approval.task_id == task.id).order_by(Approval.id))
    return view(task) | {
        "steps": [{"key": s.key, "number": s.number, "kind": s.kind, "agent_id": s.agent_id, "tool_id": s.tool_id,
                   "args": redact.clean(s.args), "output": redact.clean(s.output), "status": s.status,
                   "error": s.error, "duration_ms": s.duration_ms} for s in steps],
        "approvals": [approval_view(a) for a in approvals]}


@router.post("/tasks/{task_id}/{action}")
def control(task_id: int, action: str, db=Depends(get_db), user: User = Depends(current_user)):
    task = own_task(db, user, task_id)
    if action == "retry":
        if task.status not in ("failed", "cancelled"):
            raise HTTPException(409, "Only failed or cancelled tasks can be retried.")
        return view(submit(db, user, TaskIn(title=task.title, agent_id=task.agent_id,
                                            workflow_id=task.workflow_id, input=task.input)))
    if action == "cancel":
        if task.status in FINISHED:
            raise HTTPException(409, "This task has already finished.")
        # A running task stops at its next step; a waiting one stops now.
        stopped = db.execute(update(Task).where(Task.id == task.id, Task.status != "running")
                             .values(status="cancelled", finished_at=now(), control=""))
        if not stopped.rowcount:
            task.control = "cancel"
        else:
            db.execute(update(Approval).where(Approval.task_id == task.id, Approval.status == "pending")
                       .values(status="expired"))
    elif action == "pause":
        if task.status == "queued":
            task.status = "paused"
        elif task.status == "running":
            task.control = "pause"
        else:
            raise HTTPException(409, "Only queued or running tasks can be paused.")
    elif action in ("resume", "start"):
        if task.status != "paused":
            raise HTTPException(409, "This task is not paused.")
        if not (task.agent_id or task.workflow_id):
            raise HTTPException(409, "This task has no agent to run it.")
        task.status, task.control = "queued", ""
    else:
        raise HTTPException(404, "Unknown action")
    audit(db, user, f"task.{action}", task.title)
    db.commit()
    db.refresh(task)
    runner.wake()
    return view(task)


@router.delete("/tasks/{task_id}")
def destroy(task_id: int, db=Depends(get_db), user: User = Depends(current_user)):
    task = own_task(db, user, task_id)
    if task.status in ("queued", "running"):
        raise HTTPException(409, "Cancel the task first.")
    audit(db, user, "task.delete", task.title)
    db.delete(task)
    db.commit()
    return {"ok": True}


def approval_view(a: Approval) -> dict:
    return {f: getattr(a, f) for f in ("id", "task_id", "agent_id", "tool_id", "reason", "status", "decided_by",
                                       "decided_at", "created_at")} | {"args": redact.clean(a.args)}


@router.get("/approvals", tags=["approvals"])
def approvals(status: str = "", db=Depends(get_db), user: User = Depends(current_user)):
    query = select(Approval).where(Approval.user_id == user.id)
    if status:
        query = query.where(Approval.status == status)
    return [approval_view(a) for a in db.scalars(query.order_by(Approval.id.desc()).limit(200))]


@router.post("/approvals/{approval_id}", tags=["approvals"])
def decide(approval_id: int, data: Decision, db=Depends(get_db), user: User = Depends(interactive_user)):
    approval = db.get(Approval, approval_id)
    if approval is None or approval.user_id != user.id:
        raise HTTPException(404, "Approval not found")
    changed = db.execute(update(Approval).where(Approval.id == approval.id, Approval.status == "pending").values(
        status="approved" if data.approve else "rejected", decided_by=user.username, decided_at=now()))
    if not changed.rowcount:
        raise HTTPException(409, "This request was already decided.")
    db.execute(update(Task).where(Task.id == approval.task_id, Task.status == "waiting_approval")
               .values(status="queued"))
    audit(db, user, "approval.approve" if data.approve else "approval.reject",
          f"task {approval.task_id}: {approval.reason}")
    db.commit()
    db.refresh(approval)
    runner.wake()
    return approval_view(approval)
