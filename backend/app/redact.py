"""Keeps secrets out of logs, step records shown on screen and audit entries."""
import json
import re

SECRET_KEY = re.compile(r"pass(word|wd)?|secret|token|api[-_]?key|authorization|cookie|cvv|pin$", re.I)
PATTERNS = [
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\b(sk|pk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{12,}"),
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),
    re.compile(r"(?i)\b(password|passwd|api[-_ ]?key|secret|token)\s*[:=]\s*\S+"),
]


def text(value: str) -> str:
    for pattern in PATTERNS:
        value = pattern.sub("[redacted]", value)
    return value


def clean(value):
    if isinstance(value, dict):
        return {k: "[redacted]" if SECRET_KEY.search(str(k)) else clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return text(value) if isinstance(value, str) else value


def summary(value, limit: int = 300) -> str:
    out = json.dumps(clean(value), ensure_ascii=False, default=str)
    return out if len(out) <= limit else out[: limit - 1] + "…"


def looks_sensitive(value: str) -> bool:
    return text(value) != value
