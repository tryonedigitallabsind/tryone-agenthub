"""Example plugin tool. Enable with:  AGENTHUB_PLUGINS=examples.reverse_tool:TOOL
An administrator must then switch it on in the Tool Registry, and each agent must be given it."""
from app.tools import Tool, obj

TOOL = Tool(
    id="reverse_text",
    name="Reverse text",
    description="Reverses the characters of a text.",
    input_schema=obj({"text": {"type": "string", "maxLength": 10_000}}, ("text",)),
    output_schema=obj({"text": {"type": "string"}}, ("text",)),
    run=lambda args, context: {"text": args["text"][::-1]},
    timeout_seconds=5,
)
