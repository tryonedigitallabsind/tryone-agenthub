from app.db import Session
from app.main import sync_tools
from app.tools import REGISTRY, load_plugins


def test_a_plugin_is_disabled_until_an_admin_enables_it(admin):
    load_plugins(["examples.reverse_tool:TOOL"])
    try:
        with Session() as db:
            sync_tools(db)
            db.commit()
        agent = admin.agent("R", ["reverse_text"], [{"tool": "reverse_text", "args": {"text": "abc"}}])
        assert "disabled" in admin.run(agent_id=agent["id"])["error"]
        admin.patch("/api/tools/reverse_text", json={"enabled": True})
        assert admin.run(agent_id=agent["id"])["output"]["answer"] == {"text": "cba"}
    finally:
        REGISTRY.pop("reverse_text", None)
