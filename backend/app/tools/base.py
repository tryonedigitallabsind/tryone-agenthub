"""The tool contract and the registry. A tool is a fixed Python function: there is no shell and no eval."""
import importlib
from dataclasses import dataclass
from typing import Callable

from jsonschema import Draft202012Validator


class ToolError(ValueError):
    pass


@dataclass
class ToolContext:
    db: object  # SQLAlchemy session
    user_id: int
    agent_id: int | None
    task_id: int


@dataclass
class Tool:
    id: str
    name: str
    description: str
    input_schema: dict
    output_schema: dict
    run: Callable[[dict, ToolContext], dict]
    permissions: tuple = ()
    timeout_seconds: int = 10
    # Returns a reason when this particular call needs a person's approval, else None.
    approval: Callable[[dict, ToolContext], str | None] = lambda args, ctx: None

    def validate(self, args: dict) -> None:
        error = next(iter(Draft202012Validator(self.input_schema).iter_errors(args)), None)
        if error:
            where = ".".join(str(p) for p in error.path) or "input"
            raise ToolError(f"Invalid {where}: {error.message[:200]}")

    def validate_output(self, output) -> None:
        error = next(iter(Draft202012Validator(self.output_schema).iter_errors(output)), None)
        if error:
            raise ToolError(f"The tool returned an unexpected result: {error.message[:200]}")


def obj(properties: dict, required: tuple = ()) -> dict:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    if tool.id in REGISTRY:
        raise ValueError(f"Tool id already registered: {tool.id}")
    Draft202012Validator.check_schema(tool.input_schema)
    Draft202012Validator.check_schema(tool.output_schema)
    REGISTRY[tool.id] = tool
    return tool


def load_plugins(specs: list[str]) -> list[str]:
    """Loads tools named in AGENTHUB_PLUGINS. They stay disabled until an admin enables them."""
    loaded = []
    for spec in specs:
        module, _, attribute = spec.partition(":")
        tool = getattr(importlib.import_module(module), attribute)
        if not isinstance(tool, Tool):
            raise ValueError(f"{spec} is not a Tool")
        if tool.id not in REGISTRY:
            register(tool)
        loaded.append(tool.id)
    return loaded
