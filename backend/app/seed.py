"""Example agents and one example workflow for a new account. All of them work without a model."""
from .models import Agent, AgentConfiguration, AgentTool, Workflow, WorkflowConnection, WorkflowNode


def _step(tool, args, save_as="", when=None, retries=0):
    return {"tool": tool, "args": args, "save_as": save_as, "when": when, "retries": retries}


EXAMPLES = [
    ("Research Agent", "Research", "Finds lines in your files that match a question.", ["doc_search"],
     [_step("doc_search", {"query": "{{input.text}}", "limit": 8}, "found")],
     "Found {{steps.found.count}} matching lines:\n{{steps.found.matches}}"),
    ("Writing Agent", "Writing", "Tidies text and turns lines into bullet points.", ["text_format"],
     [_step("text_format", {"text": "{{input.text}}", "operation": "bullets"}, "list")], "{{steps.list.text}}"),
    ("Coding Assistant", "Coding Assistant", "Checks JSON. It does not run code.", ["json_parse"],
     [_step("json_parse", {"text": "{{input.text}}"}, "json")], "Valid JSON:\n{{steps.json.data}}"),
    ("Data Analyst", "Data Analyst", "Reads a CSV file. Give the file name as the task text.", ["csv_read"],
     [_step("csv_read", {"name": "{{input.text}}"}, "csv")],
     "{{steps.csv.count}} rows, columns: {{steps.csv.columns}}"),
    ("Document Assistant", "Document Assistant", "Pulls emails, links and dates out of text.", ["extract_data"],
     [_step("extract_data", {"text": "{{input.text}}", "kinds": ["emails", "urls", "dates"]}, "data")],
     "{{steps.data}}"),
    ("Planning Agent", "Planning", "Creates a follow-up task with today's date.", ["datetime", "create_task"],
     [_step("datetime", {}, "today"),
      _step("create_task", {"title": "Follow up ({{steps.today.date}})", "details": "{{input.text}}"}, "task")],
     "Created task #{{steps.task.task_id}}"),
    ("Customer Support Agent", "Customer Support", "Searches approved knowledge for an answer.", ["memory_search"],
     [_step("memory_search", {"query": "{{input.text}}"}, "notes")], "{{steps.notes.matches}}"),
    ("Task Coordinator", "Coordinator", "Sends a request to the right specialist by keyword.", ["handoff"],
     [_step("handoff", {"agent": "Data Analyst", "text": "{{input.text}}"}, "data",
            {"value": "{{input.text}}", "op": "contains", "expect": ".csv"}),
      _step("handoff", {"agent": "Document Assistant", "text": "{{input.text}}"}, "doc",
            {"value": "{{input.text}}", "op": "contains", "expect": "@"}),
      _step("handoff", {"agent": "Writing Agent", "text": "{{input.text}}"}, "write",
            {"value": "{{steps.data}}{{steps.doc}}", "op": "empty"})],
     "{{steps.data.answer}}{{steps.doc.answer}}{{steps.write.answer}}"),
]


def seed(db, user_id: int) -> None:
    agents = {}
    for name, role, description, tools, playbook, output in EXAMPLES:
        agent = Agent(user_id=user_id, name=name, role=role, instructions=description, capabilities=[description],
                      config=AgentConfiguration(playbook=playbook, output_template=output,
                                                memory_enabled="memory_search" in tools),
                      tools=[AgentTool(tool_id=t) for t in tools])
        db.add(agent)
        agents[name] = agent
    db.flush()
    node = lambda key, type_, label, settings, x, y: WorkflowNode(
        key=key, type=type_, label=label, settings=settings, x=x, y=y)
    db.add(Workflow(
        user_id=user_id, name="Contact finder", description="Extracts contacts; writes a note when emails exist.",
        nodes=[
            node("extract", "agent", "Find details", {"agent_id": agents["Document Assistant"].id,
                                                      "input": "{{input.text}}"}, 0, 80),
            node("has_email", "condition", "Has an email?",
                 {"value": "{{previous.answer}}", "op": "contains", "expect": "@"}, 260, 80),
            node("bullets", "agent", "Format note", {"agent_id": agents["Writing Agent"].id,
                                                     "input": "{{input.text}}"}, 520, 0),
            node("none", "tool", "No contacts", {"tool": "text_format", "args": {
                "text": "no contacts found", "operation": "upper"}}, 520, 170),
        ],
        connections=[WorkflowConnection(source="extract", target="has_email"),
                     WorkflowConnection(source="has_email", target="bullets", branch="true"),
                     WorkflowConnection(source="has_email", target="none", branch="false")]))
