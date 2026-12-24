"""Database tables. Everything a person creates carries user_id and is only visible to that person."""
from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target, ondelete=kw.pop("ondelete", "CASCADE")), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    is_admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class LoginSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    kind: Mapped[str] = mapped_column(String(10), default="session")  # session | api
    label: Mapped[str] = mapped_column(String(80), default="")
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(80), default="")
    instructions: Mapped[str] = mapped_column(Text, default="")
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    mode: Mapped[str] = mapped_column(String(10), default="rules")  # rules | llm
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
    config: Mapped["AgentConfiguration"] = relationship(cascade="all, delete-orphan", uselist=False, lazy="joined")
    tools: Mapped[list["AgentTool"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class AgentConfiguration(Base):
    __tablename__ = "agent_configurations"
    agent_id: Mapped[int] = fk("agents.id", primary_key=True)
    playbook: Mapped[list] = mapped_column(JSON, default=list)
    output_template: Mapped[str] = mapped_column(Text, default="")
    max_steps: Mapped[int] = mapped_column(default=8)
    max_seconds: Mapped[int] = mapped_column(default=120)
    memory_enabled: Mapped[bool] = mapped_column(default=False)
    remember_history: Mapped[bool] = mapped_column(default=False)
    retention_days: Mapped[int] = mapped_column(default=30)
    model_id: Mapped[int | None] = fk("model_configurations.id", ondelete="SET NULL", default=None)


class Tool(Base):
    __tablename__ = "tools"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text)
    input_schema: Mapped[dict] = mapped_column(JSON)
    output_schema: Mapped[dict] = mapped_column(JSON)
    permissions: Mapped[list] = mapped_column(JSON)
    timeout_seconds: Mapped[int]
    source: Mapped[str] = mapped_column(String(10), default="builtin")
    enabled: Mapped[bool] = mapped_column(default=True)


class AgentTool(Base):
    __tablename__ = "agent_tools"
    agent_id: Mapped[int] = fk("agents.id", primary_key=True)
    tool_id: Mapped[str] = fk("tools.id", primary_key=True)
    require_approval: Mapped[bool] = mapped_column(default=False)


class Workflow(Base):
    __tablename__ = "workflows"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    max_steps: Mapped[int] = mapped_column(default=30)
    max_seconds: Mapped[int] = mapped_column(default=300)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
    nodes: Mapped[list["WorkflowNode"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    connections: Mapped[list["WorkflowConnection"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class WorkflowNode(Base):
    __tablename__ = "workflow_nodes"
    __table_args__ = (UniqueConstraint("workflow_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = fk("workflows.id", index=True)
    key: Mapped[str] = mapped_column(String(40))
    type: Mapped[str] = mapped_column(String(12))  # agent | tool | condition
    label: Mapped[str] = mapped_column(String(80), default="")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    x: Mapped[float] = mapped_column(default=0)
    y: Mapped[float] = mapped_column(default=0)


class WorkflowConnection(Base):
    __tablename__ = "workflow_connections"
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = fk("workflows.id", index=True)
    source: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(40))
    branch: Mapped[str] = mapped_column(String(10), default="")  # "", "true" or "false"


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_user_status", "user_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    agent_id: Mapped[int | None] = fk("agents.id", ondelete="SET NULL", default=None)
    workflow_id: Mapped[int | None] = fk("workflows.id", ondelete="SET NULL", default=None)
    parent_id: Mapped[int | None] = fk("tasks.id", ondelete="SET NULL", default=None)
    title: Mapped[str] = mapped_column(String(150))
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict | None] = mapped_column(JSON, default=None)
    shared: Mapped[dict] = mapped_column(JSON, default=dict)
    # queued | running | paused | waiting_approval | completed | failed | cancelled
    status: Mapped[str] = mapped_column(String(20), default="queued")
    control: Mapped[str] = mapped_column(String(10), default="")  # "", "pause" or "cancel"
    error: Mapped[str] = mapped_column(Text, default="")
    active_seconds: Mapped[float] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=now)
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class TaskStep(Base):
    """State of one step. Completed steps are reused when a task resumes, so they never run twice."""
    __tablename__ = "task_steps"
    __table_args__ = (UniqueConstraint("task_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = fk("tasks.id", index=True)
    key: Mapped[str] = mapped_column(String(200))
    number: Mapped[int]
    kind: Mapped[str] = mapped_column(String(12))  # tool | llm | condition | agent
    agent_id: Mapped[int | None] = mapped_column(default=None)
    tool_id: Mapped[str] = mapped_column(String(60), default="")
    args: Mapped[dict | None] = mapped_column(JSON, default=None)
    output: Mapped[dict | None] = mapped_column(JSON, default=None)
    status: Mapped[str] = mapped_column(String(20), default="running")
    error: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(default=0)


class MemoryEntry(Base):
    __tablename__ = "memory_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    agent_id: Mapped[int | None] = fk("agents.id", default=None, index=True)  # None = approved shared knowledge
    kind: Mapped[str] = mapped_column(String(12), default="knowledge")  # knowledge | task
    key: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    agent_id: Mapped[int] = fk("agents.id", index=True)
    task_id: Mapped[int | None] = fk("tasks.id", ondelete="SET NULL", default=None)
    message: Mapped[str] = mapped_column(Text)
    reply: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    task_id: Mapped[int] = fk("tasks.id", index=True)
    step_key: Mapped[str] = mapped_column(String(200))
    agent_id: Mapped[int | None] = mapped_column(default=None)
    tool_id: Mapped[str] = mapped_column(String(60))
    args: Mapped[dict] = mapped_column(JSON)
    args_hash: Mapped[str] = mapped_column(String(64))  # an approval covers exactly these arguments
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | approved | rejected | expired
    decided_by: Mapped[str] = mapped_column(String(64), default="")
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)


class ExecutionLog(Base):
    __tablename__ = "execution_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id", index=True)
    task_id: Mapped[int] = fk("tasks.id", index=True)
    agent_id: Mapped[int | None] = mapped_column(default=None)
    step: Mapped[int] = mapped_column(default=0)
    tool_id: Mapped[str] = mapped_column(String(60), default="")
    input_summary: Mapped[str] = mapped_column(String(500), default="")
    output_summary: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20))
    error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(default=now)


class ModelConfiguration(Base):
    __tablename__ = "model_configurations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    provider: Mapped[str] = mapped_column(String(20), default="ollama")
    base_url: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(120))
    temperature: Mapped[float] = mapped_column(default=0.2)
    max_tokens: Mapped[int] = mapped_column(default=800)
    timeout_seconds: Mapped[int] = mapped_column(default=90)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", default=None, index=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(default=now)


class ApplicationSetting(Base):
    __tablename__ = "application_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
