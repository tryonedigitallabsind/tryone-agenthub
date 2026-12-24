"""Request bodies. Unknown fields are rejected."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Strict):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._@-]+$")
    password: str = Field(min_length=10, max_length=200)


class Label(Strict):
    label: str = Field(min_length=1, max_length=80)


class Condition(Strict):
    value: str = Field(max_length=2000)
    op: Literal["equals", "not_equals", "contains", "not_contains", "greater", "less", "empty", "not_empty"]
    expect: str = Field(default="", max_length=2000)


class PlaybookStep(Strict):
    tool: str = Field(max_length=60)
    args: dict = Field(default_factory=dict)
    save_as: str = Field(default="", max_length=40, pattern=r"^[A-Za-z0-9_]*$")
    when: Condition | None = None
    retries: int = Field(default=0, ge=0, le=3)


class ToolGrant(Strict):
    tool_id: str = Field(max_length=60)
    require_approval: bool = False


class AgentIn(Strict):
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(default="", max_length=80)
    instructions: str = Field(default="", max_length=10_000)
    capabilities: list[str] = Field(default_factory=list, max_length=20)
    mode: Literal["rules", "llm"] = "rules"
    active: bool = True
    tools: list[ToolGrant] = Field(default_factory=list, max_length=50)
    playbook: list[PlaybookStep] = Field(default_factory=list, max_length=30)
    output_template: str = Field(default="", max_length=10_000)
    max_steps: int = Field(default=8, ge=1, le=30)
    max_seconds: int = Field(default=120, ge=5, le=900)
    memory_enabled: bool = False
    remember_history: bool = False
    retention_days: int = Field(default=30, ge=1, le=3650)
    model_id: int | None = None


class NodeIn(Strict):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_]+$")
    type: Literal["agent", "tool", "condition"]
    label: str = Field(default="", max_length=80)
    settings: dict = Field(default_factory=dict)
    x: float = 0
    y: float = 0


class ConnectionIn(Strict):
    source: str = Field(max_length=40)
    target: str = Field(max_length=40)
    branch: Literal["", "true", "false"] = ""


class WorkflowIn(Strict):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    max_steps: int = Field(default=30, ge=1, le=100)
    max_seconds: int = Field(default=300, ge=5, le=1800)
    nodes: list[NodeIn] = Field(default_factory=list, max_length=50)
    connections: list[ConnectionIn] = Field(default_factory=list, max_length=100)


class TaskIn(Strict):
    title: str = Field(default="", max_length=150)
    agent_id: int | None = None
    workflow_id: int | None = None
    input: dict = Field(default_factory=dict)


class ToolRun(Strict):
    args: dict = Field(default_factory=dict)


class ToolToggle(Strict):
    enabled: bool


class MemoryIn(Strict):
    agent_id: int | None = None
    key: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=5000)
    expires_days: int | None = Field(default=None, ge=1, le=3650)


class Decision(Strict):
    approve: bool


class ModelIn(Strict):
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(max_length=300, pattern=r"^https?://[^\s/@]+(:\d+)?/?$")
    model: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=800, ge=16, le=8000)
    timeout_seconds: int = Field(default=90, ge=5, le=600)


class FileIn(Strict):
    name: str = Field(max_length=120)
    content: str = Field(max_length=1_000_000)


class RetentionIn(Strict):
    log_retention_days: int = Field(ge=1, le=3650)
