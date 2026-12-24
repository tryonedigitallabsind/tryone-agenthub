import pytest

from app import files, net
from app.tools import REGISTRY, Tool, ToolContext, ToolError, obj, register

CTX = ToolContext(None, 1, None, 0)


def test_every_tool_has_a_complete_definition(admin):
    rows = admin.get("/api/tools").json()
    assert len(rows) == 15
    for row in rows:
        assert row["description"] and row["input_schema"]["type"] == "object" and row["output_schema"]
        assert row["timeout_seconds"] > 0 and row["enabled"]


def test_registering_a_duplicate_or_bad_schema_fails():
    with pytest.raises(ValueError):
        register(Tool("calculator", "x", "x", obj({}), {"type": "object"}, lambda a, c: {}))
    with pytest.raises(Exception):
        register(Tool("broken", "x", "x", {"type": "nonsense"}, {"type": "object"}, lambda a, c: {}))
    assert "broken" not in REGISTRY


def test_calculator_only_does_arithmetic():
    assert REGISTRY["calculator"].run({"expression": "(2+3)*4 + sqrt(16)"}, CTX) == {"value": 24.0}
    for bad in ("__import__('os').system('id')", "open('x')", "9**9**9", "a+1", "1/0", "[1]*9"):
        with pytest.raises(ToolError):
            REGISTRY["calculator"].run({"expression": bad}, CTX)


@pytest.mark.parametrize("name", ["../x.txt", "/etc/passwd", "a/b.txt", ".env", "..txt", "x.py", "a\\b.txt", ""])
def test_path_traversal_is_refused(name):
    with pytest.raises(ValueError):
        files.resolve(1, name)


def test_symlinks_out_of_the_folder_are_refused(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    (files.root(1) / "link.txt").symlink_to(outside)
    with pytest.raises(ValueError):
        files.resolve(1, "link.txt")
    assert files.listing(1) == []


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost/", "http://10.0.0.1/", "http://192.168.1.1/", "http://169.254.169.254/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://2130706433/", "http://0x7f.1/", "http://0.0.0.0/",
    "file:///etc/passwd", "ftp://example.com/", "http://user:pw@example.com/", "http://example.com:22/",
])
def test_ssrf_addresses_are_blocked(url):
    with pytest.raises(net.BlockedURL):
        net.check_url(url)


def test_a_public_name_that_resolves_to_a_private_address_is_blocked(monkeypatch):
    monkeypatch.setattr(net, "_resolve", lambda host, port: ["93.184.216.34", "127.0.0.1"])
    with pytest.raises(net.BlockedURL):
        net.check_url("http://looks-fine.example/")


def test_csv_tools_and_formula_protection(admin):
    admin.post("/api/files", json={"name": "sales.csv", "content": "item,amount\ntea,10\ncoffee,\"1,200\"\n"})
    out = admin.post("/api/tools/csv_read/run", json={"args": {"name": "sales.csv", "sum_column": "amount"}}).json()
    assert out["output"]["sum"] == 1210 and out["output"]["count"] == 2
    user = admin.get("/api/auth/state").json()["user"]["id"]
    REGISTRY["csv_write"].run({"name": "out.csv", "rows": [{"a": "=1+1", "b": "-5"}]}, ToolContext(None, user, 0, 0))
    assert (files.root(user) / "out.csv").read_text().splitlines()[1] == "'=1+1,-5"


def test_tools_that_change_things_cannot_be_run_from_the_registry(admin):
    assert admin.post("/api/tools/file_delete/run", json={"args": {"name": "a.txt"}}).status_code == 409
    assert admin.post("/api/tools/calculator/run", json={"args": {"expression": "1", "x": 1}}).status_code == 422
