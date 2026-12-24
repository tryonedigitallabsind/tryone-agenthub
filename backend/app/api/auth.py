from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select

from ..config import get_settings
from ..models import LoginSession, User, now
from ..schemas import Credentials, Label
from ..security import (SESSION_COOKIE, SESSION_DAYS, audit, current_user, get_db, hash_password,
                        interactive_user, new_session, rate_limit, token_hash, verify_password, CLIENT_HEADER)
from ..seed import seed

router = APIRouter(prefix="/api/auth", tags=["auth"])
DUMMY = hash_password("not-a-real-password")


def public(user: User) -> dict:
    return {"id": user.id, "username": user.username, "is_admin": user.is_admin}


def _guard(request: Request) -> None:
    if CLIENT_HEADER not in request.headers:
        raise HTTPException(403, "Missing X-AgentHub-Client header.")
    rate_limit(f"auth:{request.client.host if request.client else ''}", 10)


def _cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict",
                        secure=get_settings().cookie_secure)


@router.get("/state")
def state(request: Request, db=Depends(get_db)):
    empty = db.scalar(select(func.count()).select_from(User)) == 0
    session = db.get(LoginSession, token_hash(request.cookies.get(SESSION_COOKIE, "")))
    user = db.get(User, session.user_id) if session and session.expires_at > now() else None
    return {"setup": empty, "registration": empty or get_settings().allow_registration,
            "user": public(user) if user else None}


@router.post("/register", status_code=201)
def register(data: Credentials, request: Request, response: Response, db=Depends(get_db)):
    _guard(request)
    first = db.scalar(select(func.count()).select_from(User)) == 0
    if not first and not get_settings().allow_registration:
        raise HTTPException(403, "Registration is closed.")
    if db.scalar(select(User).where(func.lower(User.username) == data.username.lower())):
        raise HTTPException(409, "That username is taken.")
    user = User(username=data.username, password_hash=hash_password(data.password), is_admin=first)
    db.add(user)
    db.flush()
    seed(db, user.id)
    _cookie(response, new_session(db, user))
    audit(db, user, "auth.register")
    db.commit()
    return public(user)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db=Depends(get_db)):
    _guard(request)
    user = db.scalar(select(User).where(func.lower(User.username) == data.username.lower()))
    if not verify_password(data.password, user.password_hash if user else DUMMY) or not user:
        audit(db, None, "auth.failed", data.username)
        db.commit()
        raise HTTPException(401, "Wrong username or password.")
    _cookie(response, new_session(db, user))
    audit(db, user, "auth.login")
    db.commit()
    return public(user)


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(get_db), user: User = Depends(current_user)):
    session = db.get(LoginSession, token_hash(request.cookies.get(SESSION_COOKIE, "")))
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.get("/tokens")
def tokens(db=Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(LoginSession).where(LoginSession.user_id == user.id, LoginSession.kind == "api"))
    return [{"id": t.token_hash[:12], "label": t.label, "expires_at": t.expires_at} for t in rows]


@router.post("/tokens", status_code=201)
def create_token(data: Label, db=Depends(get_db), user: User = Depends(interactive_user)):
    token = new_session(db, user, "api", data.label)
    audit(db, user, "token.create", data.label)
    db.commit()
    return {"token": token, "note": "Copy it now. It is not shown again."}


@router.delete("/tokens/{token_id}")
def delete_token(token_id: str, db=Depends(get_db), user: User = Depends(interactive_user)):
    for row in db.scalars(select(LoginSession).where(LoginSession.user_id == user.id, LoginSession.kind == "api")):
        if row.token_hash[:12] == token_id:
            db.delete(row)
            audit(db, user, "token.delete", row.label)
            db.commit()
            return {"ok": True}
    raise HTTPException(404, "Not found")
