"""Accounts, sessions, API tokens, rate limits and request guards."""
import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete

from .db import Session
from .models import AuditLog, LoginSession, User, now
from .redact import text

SESSION_COOKIE = "agenthub_session"
CLIENT_HEADER = "x-agenthub-client"
SESSION_DAYS = 7
TOKEN_DAYS = 90
_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, _ = stored.split("$")
        return hmac.compare_digest(hash_password(password, base64.b64decode(salt)), stored)
    except ValueError:
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(db, user: User, kind: str = "session", label: str = "") -> str:
    token = secrets.token_urlsafe(32)
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now()))
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id, kind=kind, label=label,
                        expires_at=now() + timedelta(days=TOKEN_DAYS if kind == "api" else SESSION_DAYS)))
    return token


def rate_limit(key: str, limit: int, seconds: int = 60) -> None:
    moment = time.monotonic()
    with _lock:
        hits = _hits[key]
        while hits and hits[0] < moment - seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests. Please wait a moment.")
        hits.append(moment)


def reset_rate_limits() -> None:
    with _lock:
        _hits.clear()


def get_db():
    with Session() as db:
        yield db


def current_user(request: Request, db=Depends(get_db)) -> User:
    header = request.headers.get("authorization", "")
    bearer = header[7:].strip() if header.lower().startswith("bearer ") else ""
    token = bearer or request.cookies.get(SESSION_COOKIE, "")
    session = db.get(LoginSession, token_hash(token)) if token else None
    if session is None or session.expires_at < now() or session.kind != ("api" if bearer else "session"):
        raise HTTPException(401, "Please sign in.")
    # A browser cannot add this header from another website, which blocks cross-site requests.
    if not bearer and request.method not in ("GET", "HEAD", "OPTIONS") and CLIENT_HEADER not in request.headers:
        raise HTTPException(403, "Missing X-AgentHub-Client header.")
    rate_limit(f"user:{session.user_id}", 600)
    request.state.via_token = bool(bearer)
    return db.get(User, session.user_id)


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Only an administrator can do this.")
    return user


def interactive_user(request: Request, user: User = Depends(current_user)) -> User:
    """For decisions a person must make themselves: an API token is not enough."""
    if request.state.via_token:
        raise HTTPException(403, "Sign in through the browser to do this. API tokens cannot approve.")
    return user


def audit(db, user: User | None, action: str, detail: str = "") -> None:
    db.add(AuditLog(user_id=user.id if user else None, username=user.username if user else "",
                    action=action, detail=text(detail)[:500]))
