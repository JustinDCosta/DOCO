"""Sign in, first run setup and family member management."""
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import db, security

router = APIRouter(prefix="/api")

# username -> times of recent failed sign-ins
_failures: dict[str, list[float]] = defaultdict(list)
MAX_FAILURES, WINDOW = 8, 15 * 60


class Credentials(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    username: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=8, max_length=200)
    role: str = Field("member", pattern="^(admin|member)$")


class Profile(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    password: str | None = Field(None, min_length=8, max_length=200)
    current_password: str | None = None
    ai_enabled: bool | None = None


class MemberEdit(BaseModel):
    password: str | None = Field(None, min_length=8, max_length=200)
    disabled: bool | None = None
    role: str | None = Field(None, pattern="^(admin|member)$")


def public(user) -> dict:
    return {
        "id": user["id"], "name": user["name"], "username": user["username"],
        "role": user["role"], "ai_enabled": bool(user["ai_enabled"]),
        "disabled": bool(user["disabled"]),
    }


def _sign_in(request: Request, response: Response, user_id: int) -> None:
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        security.SESSION_COOKIE, security.create_session(user_id),
        max_age=security.SESSION_DAYS * 86400, httponly=True, samesite="lax", secure=secure,
    )


@router.get("/session")
def session(request: Request):
    user = security.user_from_token(request.cookies.get(security.SESSION_COOKIE))
    return {
        "needs_setup": db.one("SELECT 1 FROM users LIMIT 1") is None,
        "user": public(user) if user else None,
    }


@router.post("/setup")
def setup(body: NewUser, request: Request, response: Response):
    with db.transaction():
        if db.one("SELECT 1 FROM users LIMIT 1"):
            raise HTTPException(409, "DOCO is already set up.")
        user_id = db.insert(
            "users", name=body.name, username=body.username, role="admin",
            password_hash=security.hash_password(body.password), created_at=db.now(),
        )
    _sign_in(request, response, user_id)
    return public(db.one("SELECT * FROM users WHERE id = ?", user_id))


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    key = body.username.lower()
    recent = [t for t in _failures[key] if t > time.time() - WINDOW]
    _failures[key] = recent
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(429, "Too many tries. Wait a few minutes.")
    user = db.one("SELECT * FROM users WHERE username = ? AND disabled = 0", body.username)
    if not user or not security.verify_password(user["password_hash"], body.password):
        recent.append(time.time())
        raise HTTPException(401, "That username and password don't match.")
    _failures.pop(key, None)
    _sign_in(request, response, user["id"])
    return public(user)


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(security.SESSION_COOKIE)
    if token:
        security.drop_session(token)
    response.delete_cookie(security.SESSION_COOKIE)
    return {"ok": True}


@router.patch("/me")
def edit_me(body: Profile, request: Request, response: Response, user=Depends(security.current_user)):
    if body.password:
        if not security.verify_password(user["password_hash"], body.current_password or ""):
            raise HTTPException(400, "Your current password is wrong.")
        db.update("users", user["id"], password_hash=security.hash_password(body.password))
        db.execute("DELETE FROM sessions WHERE user_id = ?", user["id"])
        _sign_in(request, response, user["id"])
    if body.name:
        db.update("users", user["id"], name=body.name)
    if body.ai_enabled is not None:
        db.update("users", user["id"], ai_enabled=int(body.ai_enabled))
    return public(db.one("SELECT * FROM users WHERE id = ?", user["id"]))


@router.get("/family")
def family(user=Depends(security.current_user)):
    return [public(u) for u in db.query("SELECT * FROM users ORDER BY created_at")]


@router.post("/family", status_code=201)
def add_member(body: NewUser, user=Depends(security.admin_user)):
    if db.one("SELECT 1 FROM users WHERE username = ?", body.username):
        raise HTTPException(409, "That username is taken.")
    user_id = db.insert(
        "users", name=body.name, username=body.username, role=body.role,
        password_hash=security.hash_password(body.password), created_at=db.now(),
    )
    return public(db.one("SELECT * FROM users WHERE id = ?", user_id))


@router.patch("/family/{member_id}")
def edit_member(member_id: int, body: MemberEdit, user=Depends(security.admin_user)):
    member = db.one("SELECT * FROM users WHERE id = ?", member_id)
    if not member:
        raise HTTPException(404, "No such person.")
    if member_id == user["id"] and (body.disabled or body.role == "member"):
        raise HTTPException(400, "You can't remove your own admin access.")
    changes: dict = {}
    if body.password:
        changes["password_hash"] = security.hash_password(body.password)
    if body.disabled is not None:
        changes["disabled"] = int(body.disabled)
    if body.role:
        changes["role"] = body.role
    db.update("users", member_id, **changes)
    if body.password or body.disabled:
        db.execute("DELETE FROM sessions WHERE user_id = ?", member_id)
    return public(db.one("SELECT * FROM users WHERE id = ?", member_id))
