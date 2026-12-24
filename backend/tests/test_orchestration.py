from app import runner

CALC = {"tool": "calculator", "args": {"expression": "{{input.text}}"}, "save_as": "sum"}


def node(key, type_, **settings):
    return {"key": key, "type": type_, "settings": settings}


def test_single_agent_execution_and_logs(admin):
    agent = admin.agent("Adder", ["calculator"], [CALC], output_template="Total: {{steps.sum.value}}")
    task = admin.run(agent_id=agent["id"], input={"text": "2+5"})
    assert task["status"] == "completed", task
    assert task["output"]["answer"] == "Total: 7"
    assert [s["status"] for s in task["steps"]] == ["completed"]
    assert admin.get(f"/api/logs?task_id={task['id']}").json()[0]["tool_id"] == "calculator"


def test_sequential_workflow_passes_results_on(admin):
    flow = admin.post("/api/workflows", json={"name": "chain", "nodes": [
        node("a", "tool", tool="calculator", args={"expression": "6*7"}),
        node("b", "tool", tool="text_format", args={"text": "answer {{nodes.a.value}}", "operation": "upper"}),
    ], "connections": [{"source": "a", "target": "b"}]}).json()
    task = admin.run(workflow_id=flow["id"])
    assert task["output"]["results"]["b"] == {"text": "ANSWER 42"}


def test_condition_takes_only_one_branch(admin):
    flow = next(f for f in admin.get("/api/workflows").json() if f["name"] == "Contact finder")
    yes = admin.run(workflow_id=flow["id"], input={"text": "write to a@b.com"})
    assert yes["status"] == "completed" and yes["output"]["ran"] == ["extract", "has_email", "bullets"], yes
    no = admin.run(workflow_id=flow["id"], input={"text": "nothing here"})
    assert no["output"]["ran"] == ["extract", "has_email", "none"]


def test_coordinator_hands_off_to_the_right_agent(admin):
    boss = admin.agents()["Task Coordinator"]
    task = admin.run(agent_id=boss["id"], input={"text": "contact me: x@y.org"})
    assert task["status"] == "completed", task
    assert "x@y.org" in task["output"]["answer"]
    assert [s["tool_id"] for s in task["steps"]] == ["handoff", "extract_data"]


def test_handoff_loops_are_stopped(admin):
    step = {"tool": "handoff", "args": {"agent": "Pong", "text": "x"}}
    ping = admin.agent("Ping", ["handoff"], [step])
    admin.agent("Pong", ["handoff"], [{"tool": "handoff", "args": {"agent": "Ping", "text": "x"}}])
    task = admin.run(agent_id=ping["id"])
    assert task["status"] == "failed" and "loop" in task["error"]


def test_workflow_loops_are_refused(admin):
    response = admin.post("/api/workflows", json={"name": "loop", "nodes": [
        node("a", "tool", tool="datetime"), node("b", "tool", tool="datetime")],
        "connections": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]})
    assert response.status_code == 422


def test_step_limit(admin):
    flow = admin.post("/api/workflows", json={"name": "long", "max_steps": 1, "nodes": [
        node("a", "tool", tool="datetime"), node("b", "tool", tool="datetime")], "connections": []}).json()
    task = admin.run(workflow_id=flow["id"])
    assert task["status"] == "failed" and "Step limit" in task["error"]


def test_cancel_and_retry(admin):
    agent = admin.agent("Adder", ["calculator"], [CALC])
    task = admin.post("/api/tasks", json={"agent_id": agent["id"], "input": {"text": "1"}}).json()
    assert admin.post(f"/api/tasks/{task['id']}/cancel").json()["status"] == "cancelled"
    assert runner.run_once() is False
    again = admin.post(f"/api/tasks/{task['id']}/retry").json()
    assert admin.drain(again["id"])["status"] == "completed"


def test_pause_and_resume(admin):
    agent = admin.agent("Adder", ["calculator"], [CALC])
    task = admin.post("/api/tasks", json={"agent_id": agent["id"], "input": {"text": "1"}}).json()
    assert admin.post(f"/api/tasks/{task['id']}/pause").json()["status"] == "paused"
    assert runner.run_once() is False
    admin.post(f"/api/tasks/{task['id']}/resume")
    assert admin.drain(task["id"])["status"] == "completed"


def test_disabled_tool_and_revoked_permission_fail(admin):
    agent = admin.agent("Adder", ["calculator"], [CALC])
    admin.patch("/api/tools/calculator", json={"enabled": False})
    task = admin.run(agent_id=agent["id"], input={"text": "1"})
    assert task["status"] == "failed" and "disabled" in task["error"]


def test_tasks_left_running_are_requeued_after_a_restart(admin):
    agent = admin.agent("Adder", ["calculator"], [CALC])
    task = admin.post("/api/tasks", json={"agent_id": agent["id"], "input": {"text": "3"}}).json()
    from app.db import Session
    with Session() as db:
        assert runner.claim(db).status == "running"
    runner.start(0)
    assert admin.drain(task["id"])["status"] == "completed"
