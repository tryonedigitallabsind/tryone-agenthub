"""The built-in tools."""
import ast
import csv
import io
import json
import math
import operator
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select

from .. import files, net, redact
from ..models import MemoryEntry, Task, now
from .base import Tool, ToolContext, ToolError, obj, register

TEXT = {"type": "string", "maxLength": 100_000}
ANY = {"type": "object"}
MAX_FILE_BYTES = 1_000_000

# ---- calculator ------------------------------------------------------------
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
          ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
FUNCTIONS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max, "floor": math.floor,
             "ceil": math.ceil}


def _eval(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise ToolError("Power is too large")
        value = BINARY[type(node.op)](left, right)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        value = UNARY[type(node.op)](_eval(node.operand))
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS \
            and not node.keywords:
        value = FUNCTIONS[node.func.id](*[_eval(a) for a in node.args])
    else:
        raise ToolError("Only numbers, + - * / // % **, brackets and sqrt, abs, round, min, max, floor, ceil")
    if isinstance(value, complex) or abs(value) > 1e100:
        raise ToolError("Result is out of range")
    return value


def calculator(args, ctx):
    try:
        return {"value": _eval(ast.parse(args["expression"], mode="eval").body)}
    except ToolError:
        raise
    except (SyntaxError, ArithmeticError, ValueError, TypeError, RecursionError) as exc:
        raise ToolError(f"Cannot calculate that: {type(exc).__name__}") from exc


def date_time(args, ctx):
    offset = timezone(timedelta(minutes=args.get("utc_offset_minutes", 0)))
    moment = datetime.now(offset) + timedelta(days=args.get("add_days", 0))
    return {"iso": moment.isoformat(timespec="seconds"), "date": moment.date().isoformat(),
            "weekday": moment.strftime("%A")}


FORMATS = {
    "upper": str.upper, "lower": str.lower, "title": str.title, "trim": str.strip,
    "collapse_spaces": lambda t: " ".join(t.split()),
    "slug": lambda t: re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-"),
    "bullets": lambda t: "\n".join(f"- {line.strip()}" for line in t.splitlines() if line.strip()),
    "word_count": lambda t: str(len(t.split())),
}


def text_format(args, ctx):
    return {"text": FORMATS[args["operation"]](args["text"])}


def json_parse(args, ctx):
    try:
        data = json.loads(args["text"])
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ToolError(f"Invalid JSON: {str(exc)[:200]}") from exc
    for part in filter(None, args.get("path", "").split(".")):
        if isinstance(data, dict) and part in data:
            data = data[part]
        elif isinstance(data, list) and part.isdigit() and int(part) < len(data):
            data = data[int(part)]
        else:
            raise ToolError(f"Path not found: {part}")
    return {"data": data}


# ---- files -----------------------------------------------------------------
def _read(ctx: ToolContext, name: str) -> str:
    path = files.resolve(ctx.user_id, name)
    if not path.is_file():
        raise ToolError(f"File not found: {name}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ToolError("File is larger than 1 MB")
    return path.read_text("utf-8", errors="replace")


def file_read(args, ctx):
    return {"name": args["name"], "text": _read(ctx, args["name"])[:50_000]}


def csv_read(args, ctx):
    reader = csv.DictReader(io.StringIO(_read(ctx, args["name"])))
    rows = []
    for row in reader:
        rows.append({str(k): v for k, v in row.items() if k is not None})
        if len(rows) >= args.get("limit", 500):
            break
    result = {"columns": reader.fieldnames or [], "rows": rows, "count": len(rows)}
    column = args.get("sum_column")
    if column:
        try:
            result["sum"] = sum(float(r[column].replace(",", "")) for r in rows if r.get(column, "").strip())
        except (KeyError, ValueError, AttributeError) as exc:
            raise ToolError(f"Column {column} is not numeric") from exc
    return result


def _safe_cell(value):
    text = "" if value is None else str(value)
    # Spreadsheets run cells that start with these as formulas.
    if text[:1] in ("=", "+", "-", "@", "\t") and not re.fullmatch(r"[+-]?\d+(\.\d+)?", text):
        return "'" + text
    return text


def csv_write(args, ctx):
    path = files.resolve(ctx.user_id, args["name"])
    if path.suffix.lower() != ".csv":
        raise ToolError("The file name must end in .csv")
    rows = args["rows"]
    columns = list(dict.fromkeys(k for row in rows for k in row))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_safe_cell(c) for c in columns])
    writer.writerows([[_safe_cell(row.get(c)) for c in columns] for row in rows])
    data = out.getvalue()
    if len(data.encode()) > MAX_FILE_BYTES:
        raise ToolError("The CSV would be larger than 1 MB")
    path.write_text(data, "utf-8")
    return {"name": path.name, "rows": len(rows)}


def csv_write_approval(args, ctx):
    try:
        path = files.resolve(ctx.user_id, str(args.get("name", "")))
    except ValueError:
        return None
    return f"Overwrite the existing file {path.name}" if path.exists() else None


def file_delete(args, ctx):
    path = files.resolve(ctx.user_id, args["name"])
    if not path.is_file():
        raise ToolError(f"File not found: {args['name']}")
    path.unlink()
    return {"deleted": path.name}


def doc_search(args, ctx):
    words = [w for w in re.findall(r"\w+", args["query"].lower()) if len(w) > 1]
    hits = []
    for item in files.listing(ctx.user_id):
        try:
            content = _read(ctx, item["name"])
        except ValueError:
            continue
        for number, line in enumerate(content.splitlines(), 1):
            score = sum(w in line.lower() for w in words)
            if score:
                hits.append({"file": item["name"], "line": number, "score": score, "text": line.strip()[:300]})
    hits.sort(key=lambda h: (-h["score"], h["file"], h["line"]))
    return {"matches": hits[: args.get("limit", 10)], "count": len(hits)}


PATTERNS = {
    "emails": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    "urls": r"https?://[^\s<>\"')]+",
    "dates": r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    "numbers": r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?",
    "phones": r"(?<!\w)\+?\d[\d ()-]{7,}\d",
}


def extract_data(args, ctx):
    return {kind: list(dict.fromkeys(re.findall(PATTERNS[kind], args["text"])))[:200] for kind in args["kinds"]}


# ---- network ---------------------------------------------------------------
def http_request(args, ctx):
    try:
        return net.request(args.get("method", "GET"), args["url"], body=args.get("body", ""),
                           headers=args.get("headers"), timeout=15)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def http_approval(args, ctx):
    method = args.get("method", "GET")
    return f"Send an external {method} request to {str(args.get('url', ''))[:150]}"


# ---- tasks, handoff, memory ------------------------------------------------
def create_task(args, ctx):
    """Creates a to-do that a person can run from the Task Manager. It never starts by itself."""
    task = Task(user_id=ctx.user_id, parent_id=ctx.task_id, agent_id=ctx.agent_id, title=args["title"],
                input={"text": args.get("details", "")}, status="paused")
    ctx.db.add(task)
    ctx.db.flush()
    return {"task_id": task.id, "status": "paused"}


def handoff(args, ctx):
    raise ToolError("handoff is carried out by the orchestrator")


def _visible(ctx):
    return (MemoryEntry.user_id == ctx.user_id,
            or_(MemoryEntry.agent_id == ctx.agent_id, MemoryEntry.agent_id.is_(None)),
            or_(MemoryEntry.expires_at.is_(None), MemoryEntry.expires_at > now()))


def memory_search(args, ctx):
    words = [w for w in re.findall(r"\w+", args["query"].lower()) if len(w) > 1]
    entries = ctx.db.scalars(select(MemoryEntry).where(*_visible(ctx)).order_by(MemoryEntry.updated_at.desc())
                             .limit(1000))
    scored = [(sum(w in f"{e.key} {e.content}".lower() for w in words), e) for e in entries]
    scored = sorted([s for s in scored if s[0]], key=lambda s: -s[0])[: args.get("limit", 5)]
    return {"matches": [{"key": e.key, "content": e.content[:2000], "shared": e.agent_id is None}
                        for _, e in scored]}


def memory_save(args, ctx):
    from ..models import Agent

    agent = ctx.db.get(Agent, ctx.agent_id) if ctx.agent_id else None
    if not agent or not agent.config.memory_enabled:
        raise ToolError("Memory is turned off for this agent")
    if redact.looks_sensitive(f"{args['key']}: {args['content']}"):
        raise ToolError("Refused: this looks like a password, key or card number")
    entry = ctx.db.scalar(select(MemoryEntry).where(
        MemoryEntry.user_id == ctx.user_id, MemoryEntry.agent_id == ctx.agent_id, MemoryEntry.key == args["key"]))
    if entry is None:
        entry = MemoryEntry(user_id=ctx.user_id, agent_id=ctx.agent_id, kind="task", key=args["key"])
        ctx.db.add(entry)
    entry.content = args["content"]
    entry.expires_at = now() + timedelta(days=agent.config.retention_days)
    return {"saved": args["key"]}


NAME = {"type": "string", "minLength": 1, "maxLength": 120}
SHORT = {"type": "string", "minLength": 1, "maxLength": 1000}
LIMIT = {"type": "integer", "minimum": 1, "maximum": 1000}


def _register(tool_id, name, description, schema, run, permissions=(), **kw):
    register(Tool(tool_id, name, description, schema, kw.pop("output", ANY), run, permissions, **kw))


_register("calculator", "Calculator", "Arithmetic on numbers. No code is executed.",
          obj({"expression": {"type": "string", "minLength": 1, "maxLength": 500}}, ("expression",)), calculator,
          output=obj({"value": {"type": "number"}}, ("value",)), timeout_seconds=5)
_register("datetime", "Date and time", "Current date and time, optionally shifted by days.",
          obj({"utc_offset_minutes": {"type": "integer", "minimum": -720, "maximum": 840},
               "add_days": {"type": "integer", "minimum": -36500, "maximum": 36500}}), date_time)
_register("text_format", "Text formatter", "Change case, trim, slug, bullets or count words.",
          obj({"text": TEXT, "operation": {"enum": sorted(FORMATS)}}, ("text", "operation")), text_format)
_register("json_parse", "JSON parser", "Parse JSON text and optionally pick a value with a dotted path.",
          obj({"text": TEXT, "path": {"type": "string", "maxLength": 200}}, ("text",)), json_parse)
_register("csv_read", "CSV reader", "Read a CSV file from your approved folder; can total a column.",
          obj({"name": NAME, "limit": LIMIT, "sum_column": NAME}, ("name",)), csv_read, ("files:read",))
_register("csv_write", "CSV writer", "Write rows to a CSV file. Overwriting needs approval.",
          obj({"name": NAME, "rows": {"type": "array", "minItems": 1, "maxItems": 2000, "items": ANY}},
              ("name", "rows")), csv_write, ("files:write",), approval=csv_write_approval)
_register("doc_search", "Local document search", "Keyword search over the files in your approved folder.",
          obj({"query": SHORT, "limit": LIMIT}, ("query",)), doc_search, ("files:read",))
_register("file_read", "File reader", "Read a text file from your approved folder.",
          obj({"name": NAME}, ("name",)), file_read, ("files:read",))
_register("file_delete", "File delete", "Delete a file in your approved folder. Always needs approval.",
          obj({"name": NAME}, ("name",)), file_delete, ("files:delete",),
          approval=lambda a, c: f"Delete the file {str(a.get('name', ''))[:120]}")
_register("extract_data", "Data extraction", "Find emails, URLs, dates, numbers or phone numbers in text.",
          obj({"text": TEXT, "kinds": {"type": "array", "minItems": 1, "uniqueItems": True,
                                       "items": {"enum": sorted(PATTERNS)}}}, ("text", "kinds")), extract_data)
_register("http_request", "HTTP request", "One request to a public website. Needs approval; private addresses "
          "are blocked; redirects are not followed.",
          obj({"url": {"type": "string", "maxLength": 2000}, "method": {"enum": ["GET", "POST", "PUT", "DELETE"]},
               "body": {"type": "string", "maxLength": 50_000},
               "headers": {"type": "object", "additionalProperties": {"type": "string", "maxLength": 2000}}},
              ("url",)), http_request, ("network:external",), timeout_seconds=20, approval=http_approval)
_register("create_task", "Create task", "Add a to-do in the Task Manager. It does not run by itself.",
          obj({"title": {"type": "string", "minLength": 1, "maxLength": 150}, "details": TEXT}, ("title",)),
          create_task, ("tasks:create",))
_register("handoff", "Agent handoff", "Ask another of your agents to do a piece of work and use its answer.",
          obj({"agent": NAME, "text": TEXT}, ("agent", "text")), handoff, ("agents:delegate",))
_register("memory_search", "Memory search", "Search this agent's memory and your approved shared knowledge.",
          obj({"query": SHORT, "limit": LIMIT}, ("query",)), memory_search, ("memory:read",))
_register("memory_save", "Memory save", "Save a note to this agent's memory. Secrets are refused.",
          obj({"key": NAME, "content": {"type": "string", "minLength": 1, "maxLength": 5000}}, ("key", "content")),
          memory_save, ("memory:write",))
