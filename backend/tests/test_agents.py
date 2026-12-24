from fastapi.testclient import TestClient

from .conftest import HEADERS


def test_agent_create_update_duplicate_activate_delete(admin):
    agent = admin.agent("Adder", ["calculator"], [{"tool": "calculator", "args": {"expression": "{{input.text}}"}}])
    body = {"name": "Adder 2", "tools": [{"tool_id": "calculator"}], "playbook": agent["playbook"], "max_steps": 3}
    assert admin.put(f"/api/agents/{agent['id']}", json=body).json()["max_steps"] == 3
    copy = admin.post(f"/api/agents/{agent['id']}/duplicate").json()
    assert copy["name"] == "Adder 2 copy" and copy["playbook"] == agent["playbook"]
    assert admin.post(f"/api/agents/{agent['id']}/deactivate").json()["active"] is False
    assert admin.post("/api/tasks", json={"agent_id": agent["id"]}).status_code == 409
    assert admin.post(f"/api/agents/{agent['id']}/activate").json()["active"] is True
    assert admin.delete(f"/api/agents/{agent['id']}").status_code == 200
    assert admin.get(f"/api/agents/{agent['id']}").status_code == 404


def test_playbook_cannot_use_an_unassigned_tool(admin):
    response = admin.post("/api/agents", json={"name": "X", "tools": [], "playbook": [{"tool": "calculator"}]})
    assert response.status_code == 422


def test_api_needs_authentication_and_the_client_header(app, admin):
    anonymous = TestClient(app, headers=HEADERS)
    for path in ("/api/agents", "/api/tasks", "/api/memory", "/api/logs", "/api/approvals", "/api/export"):
        assert anonymous.get(path).status_code == 401, path
    del admin.http.headers["X-AgentHub-Client"]
    assert admin.post("/api/memory", json={"key": "a", "content": "b"}).status_code == 403


def test_unknown_host_is_rejected(admin):
    assert admin.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_users_cannot_see_each_other(admin, other):
    agent = admin.agents()["Writing Agent"]
    task = admin.run(agent_id=agent["id"], input={"text": "a"})
    admin.post("/api/files", json={"name": "secret.txt", "content": "mine"})
    for path in (f"/api/agents/{agent['id']}", f"/api/tasks/{task['id']}"):
        assert other.get(path).status_code == 404
    assert other.post("/api/tasks", json={"agent_id": agent["id"]}).status_code == 404
    assert other.get("/api/files").json() == []
    assert other.get("/api/logs").json() == []


def test_api_token_works_but_cannot_approve(app, admin):
    token = admin.post("/api/auth/tokens", json={"label": "ci"}).json()["token"]
    robot = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    assert robot.get("/api/agents").status_code == 200
    assert robot.post("/api/approvals/1", json={"approve": True}).status_code == 403


def test_non_admin_cannot_change_tools_or_models(other):
    assert other.patch("/api/tools/calculator", json={"enabled": False}).status_code == 403
    assert other.post("/api/models", json={"name": "m", "base_url": "http://x", "model": "y"}).status_code == 403
