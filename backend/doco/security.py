"""Passwords, sessions and encryption of the secrets we have to keep."""
import hashlib
import os
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request

from . import db
from .config import config

SESSION_COOKIE = "doco_session"
SESSION_DAYS = 90
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.insert("sessions", token_hash=_digest(token), user_id=user_id,
              expires_at=time.time() + SESSION_DAYS * 86400)
    return token


def drop_session(token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", _digest(token))


def user_from_token(token: str | None):
    if not token:
        return None
    return db.one(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ? AND u.disabled = 0",
        _digest(token), time.time(),
    )


def current_user(request: Request):
    user = user_from_token(request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(401, "Please sign in again.")
    return user


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Only an admin can do that.")
    return user


def _fernet() -> Fernet:
    path = config.data_dir / "secret.key"
    if not path.exists():
        config.prepare()
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, Fernet.generate_key())
            os.close(fd)
        except FileExistsError:
            pass
    return Fernet(path.read_bytes())


def seal(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode() if value else ""


def unseal(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode() if value else ""
