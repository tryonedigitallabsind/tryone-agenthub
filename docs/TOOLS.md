# Writing a tool

A tool is a `Tool` object: id, name, description, input and output JSON schema, a time limit and a `run(args, context)` function. See [examples/reverse_tool.py](../examples/reverse_tool.py).

```bash
# from backend/, with the repository root on the Python path
PYTHONPATH=.. AGENTHUB_PLUGINS=examples.reverse_tool:TOOL uvicorn app.main:app
```
In the Docker image the `examples` package is already importable.

A plugin is never trusted automatically: it must be listed in `AGENTHUB_PLUGINS`, is **disabled** until an administrator enables it, and each agent must be granted it.

Plugin code runs with the same rights as AgentHub. There is no sandbox, so install only code you have read.

Guidelines: keep the schema strict, validate again inside `run`, use `app.net` for HTTP (it blocks private addresses) and `app.files` for files, never start shell commands, and never return secrets.
