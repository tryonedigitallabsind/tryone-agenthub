import pytest
from fastapi.testclient import TestClient

from app import db as database
from app import runner, security
from app.config import get_settings
from app.main import create_app, startup

HEADERS = {"X-AgentHub-Client": "test"}
PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTHUB_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AGENTHUB_ALLOWED_HOSTS", "testserver")
    monkeypatch.setenv("AGENTHUB_ALLOW_REGISTRATION", "true")
    get_settings.cache_clear()
    database.reset_engine()
    security.reset_rate_limits()
    startup()
    yield
    database.reset_engine()
    get_settings.cache_clear()


class Client:
    def __init__(self, app, name):
        self.http = TestClient(app, headers=HEADERS)
        response = self.http.post("/api/auth/register", json={"username": name, "password": PASSWORD})
        assert response.status_code == 201, response.text

    def __getattr__(self, item):
        return getattr(self.http, item)

    def agents(self):
        return {a["name"]: a for a in self.get("/api/agents").json()}

    def run(self, **body):
        response = self.post("/api/tasks", json=body)
        assert response.status_code == 202, response.text
        return self.drain(response.json()["id"])

    def drain(self, task_id):
        while runner.run_once():
            pass
        return self.get(f"/api/tasks/{task_id}").json()

    def agent(self, name, tools, playbook, **extra):
        response = self.post("/api/agents", json={
            "name": name, "tools": [t if isinstance(t, dict) else {"tool_id": t} for t in tools],
            "playbook": playbook, **extra})
        assert response.status_code == 201, response.text
        return response.json()


@pytest.fixture
def app():
    return create_app()  # not used as a context manager, so no background threads: tests drive the worker


@pytest.fixture
def admin(app):
    return Client(app, "admin")


@pytest.fixture
def other(app, admin):
    return Client(app, "other")
