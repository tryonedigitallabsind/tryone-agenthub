import json

from sqlalchemy import inspect

from app import ollama
from app.db import get_engine, migrate


def llm_agent(admin, tools, url="http://127.0.0.1:9"):
    model = admin.post("/api/models", json={"name": "local", "base_url": url, "model": "test"}).json()
    return admin.agent("Thinker", tools, [], mode="llm", model_id=model["id"], remember_history=True)


def test_ollama_unavailable_is_reported_clearly(admin):
    assert admin.get("/api/models/status").status_code == 200
    agent = llm_agent(admin, [])
    assert admin.get(f"/api/models/status?model_id={agent['model_id']}").json()["available"] is False
    task = admin.run(agent_id=agent["id"], input={"text": "hi"})
    assert task["status"] == "failed" and "Ollama is not reachable" in task["error"]


def test_model_can_use_only_assigned_tools(admin, monkeypatch):
    replies = iter([
        {"tool": "file_delete", "args": {"name": "a.txt"}},
        {"tool": "calculator", "args": {"expression": "20+22"}},
        {"final": "42"},
    ])
    seen = []

    def fake(config, messages):
        seen.append(messages[-1]["content"])
        return json.dumps(next(replies))

    monkeypatch.setattr(ollama, "chat", fake)
    agent = llm_agent(admin, ["calculator"])
    task = admin.run(agent_id=agent["id"], input={"text": "add"})
    assert task["status"] == "completed" and task["output"]["answer"] == "42", task
    assert "not allowed" in seen[1] and '"value": 42' in seen[2]
    assert admin.get(f"/api/agents/{agent['id']}/history").json()["conversations"][0]["reply"] == "42"


def test_model_turns_are_not_repeated_after_approval(admin, monkeypatch):
    calls = []

    def fake(config, messages):
        calls.append(1)
        return json.dumps({"tool": "file_delete", "args": {"name": "a.txt"}} if len(calls) == 1 else {"final": "ok"})

    monkeypatch.setattr(ollama, "chat", fake)
    admin.post("/api/files", json={"name": "a.txt", "content": "x"})
    agent = llm_agent(admin, ["file_delete"])
    task = admin.run(agent_id=agent["id"], input={"text": "clean"})
    assert task["status"] == "waiting_approval"
    admin.post(f"/api/approvals/{admin.get('/api/approvals').json()[0]['id']}", json={"approve": True})
    assert admin.drain(task["id"])["status"] == "completed" and len(calls) == 2


def test_migrations_create_every_table_and_can_run_twice():
    migrate()
    tables = set(inspect(get_engine()).get_table_names())
    assert {"users", "agents", "agent_configurations", "tools", "agent_tools", "tasks", "task_steps", "workflows",
            "workflow_nodes", "workflow_connections", "memory_entries", "conversations", "approvals",
            "execution_logs", "model_configurations", "audit_logs", "application_settings"} <= tables


def test_models_match_the_migration():
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from app.db import Base

    with get_engine().connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
