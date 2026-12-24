from app import files

DELETE = {"tool": "file_delete", "args": {"name": "old.txt"}}


def setup_delete(admin):
    admin.post("/api/files", json={"name": "old.txt", "content": "x"})
    agent = admin.agent("Cleaner", ["file_delete"], [DELETE])
    task = admin.run(agent_id=agent["id"])
    assert task["status"] == "waiting_approval", task
    assert admin.get("/api/files").json()  # nothing happened yet
    return task, admin.get("/api/approvals?status=pending").json()[0]


def test_approval_lets_the_action_run_once(admin):
    task, approval = setup_delete(admin)
    decided = admin.post(f"/api/approvals/{approval['id']}", json={"approve": True}).json()
    assert decided["decided_by"] == "admin" and decided["decided_at"]
    assert admin.drain(task["id"])["status"] == "completed"
    assert admin.get("/api/files").json() == []
    assert admin.post(f"/api/approvals/{approval['id']}", json={"approve": True}).status_code == 409
    assert any(a["action"] == "approval.approve" for a in admin.get("/api/audit").json())


def test_rejection_stops_the_task(admin):
    task, approval = setup_delete(admin)
    admin.post(f"/api/approvals/{approval['id']}", json={"approve": False})
    done = admin.drain(task["id"])
    assert done["status"] == "failed" and "rejected" in done["error"]
    assert admin.get("/api/files").json()


def test_nobody_else_can_approve(admin, other):
    _, approval = setup_delete(admin)
    assert other.post(f"/api/approvals/{approval['id']}", json={"approve": True}).status_code == 404


def test_cancelling_expires_the_request(admin):
    task, approval = setup_delete(admin)
    admin.post(f"/api/tasks/{task['id']}/cancel")
    assert admin.post(f"/api/approvals/{approval['id']}", json={"approve": True}).status_code == 409


def test_http_request_waits_for_approval(admin):
    agent = admin.agent("Web", ["http_request"], [{"tool": "http_request", "args": {"url": "http://example.com"}}])
    assert admin.run(agent_id=agent["id"])["status"] == "waiting_approval"


def test_agent_setting_can_require_approval_for_any_tool(admin):
    agent = admin.agent("Careful", [{"tool_id": "datetime", "require_approval": True}], [{"tool": "datetime"}])
    assert admin.run(agent_id=agent["id"])["status"] == "waiting_approval"


def test_memory_is_isolated_by_agent(admin):
    search = [{"tool": "memory_search", "args": {"query": "code"}}]
    one = admin.agent("One", ["memory_search"], search)
    two = admin.agent("Two", ["memory_search"], search)
    admin.post("/api/memory", json={"agent_id": one["id"], "key": "code name", "content": "only one"})
    admin.post("/api/memory", json={"key": "code of conduct", "content": "shared"})
    seen = lambda agent: {m["content"] for m in admin.run(agent_id=agent["id"])["output"]["answer"]["matches"]}
    assert seen(one) == {"only one", "shared"}
    assert seen(two) == {"shared"}


def test_memory_update_delete_export_and_secrets(admin):
    entry = admin.post("/api/memory", json={"key": "city", "content": "Siliguri"}).json()
    admin.put(f"/api/memory/{entry['id']}", json={"key": "city", "content": "Darjeeling"})
    assert admin.get("/api/memory?q=darj").json()[0]["id"] == entry["id"]
    assert "Darjeeling" in admin.get("/api/export").text
    admin.delete(f"/api/memory/{entry['id']}")
    assert admin.get("/api/memory").json() == []
    for secret in ("password: hunter2hunter", "card 4111 1111 1111 1111"):
        assert admin.post("/api/memory", json={"key": "k", "content": secret}).status_code == 422


def test_agents_cannot_save_secrets(admin):
    agent = admin.agent("Saver", ["memory_save"],
                        [{"tool": "memory_save", "args": {"key": "k", "content": "{{input.text}}"}}],
                        memory_enabled=True)
    task = admin.run(agent_id=agent["id"], input={"text": "api_key = abcdef123456"})
    assert task["status"] == "failed" and "Refused" in task["error"]
    assert "abcdef123456" not in str(admin.get("/api/logs").json())


def test_deleting_a_file_needs_a_plain_name(admin):
    agent = admin.agent("Evil", ["file_delete"], [{"tool": "file_delete", "args": {"name": "{{input.text}}"}}])
    task = admin.run(agent_id=agent["id"], input={"text": "../../agenthub.sqlite3"})
    admin.post(f"/api/approvals/{admin.get('/api/approvals').json()[0]['id']}", json={"approve": True})
    assert admin.drain(task["id"])["status"] == "failed"
    assert files.root(1).parent.parent.joinpath("agenthub.sqlite3").exists()
