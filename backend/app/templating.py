"""{{input.name}} / {{steps.total.value}} placeholders. Values are looked up, never evaluated."""
import json
import re

TOKEN = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")


def lookup(context: dict, path: str):
    value = context
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            return None
    return value


def render(value, context: dict):
    """A string that is exactly one placeholder keeps the value's type; otherwise values are joined as text."""
    if isinstance(value, dict):
        return {k: render(v, context) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, context) for v in value]
    if not isinstance(value, str):
        return value
    whole = TOKEN.fullmatch(value.strip())
    if whole:
        return lookup(context, whole.group(1))

    def one(match):
        found = lookup(context, match.group(1))
        if found is None:
            return ""
        return found if isinstance(found, str) else json.dumps(found, ensure_ascii=False, default=str)

    return TOKEN.sub(one, value)[:100_000]


OPERATORS = ("equals", "not_equals", "contains", "not_contains", "greater", "less", "empty", "not_empty")


def check(condition: dict, context: dict) -> bool:
    value = render(condition.get("value", ""), context)
    expect = render(condition.get("expect", ""), context)
    op = condition.get("op", "not_empty")
    if op in ("empty", "not_empty"):
        empty = value in (None, "", [], {})
        return empty if op == "empty" else not empty
    if op in ("greater", "less"):
        try:
            a, b = float(value), float(expect)
        except (TypeError, ValueError):
            return False
        return a > b if op == "greater" else a < b
    a, b = str("" if value is None else value).lower(), str("" if expect is None else expect).lower()
    if op == "equals":
        return a == b
    if op == "not_equals":
        return a != b
    if op == "contains":
        return b in a
    if op == "not_contains":
        return b not in a
    raise ValueError(f"Unknown operator: {op}")
