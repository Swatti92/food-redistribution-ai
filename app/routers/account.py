"""Accounts: sign in, create a donor account, who am I."""
import os
import re
import time

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import create_token, current_user
from app.db import get_connection
from app.security import DUMMY_HASH, hash_password, verify_password

router = APIRouter(tags=["accounts"])

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")

# ---------------------------------------------------------------- auth

_fails: dict = {}  # username -> (count, locked_until); per API process
MAX_FAILS, LOCK_SECONDS = 5, 60


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=100)


def _token_response(user_id, role, ngo_id, username, full_name):
    return {
        "access_token": create_token(user_id, role, ngo_id, username),
        "token_type": "bearer",
        "role": role,
        "ngo_id": ngo_id,
        "username": username,
        "full_name": full_name,
    }


@router.post("/auth/login")
def login(data: LoginIn):
    key = data.username.strip().lower()
    count, locked_until = _fails.get(key, (0, 0))
    if locked_until > time.time():
        raise HTTPException(429, "Too many failed attempts. Try again in a minute.")

    # 1) admin defined in .env
    env_user = os.getenv("APP_ADMIN_USER", "")
    env_hash = os.getenv("APP_ADMIN_PASSWORD_HASH", "")
    if env_user and env_hash and data.username.strip() == env_user:
        if verify_password(data.password, env_hash):
            _fails.pop(key, None)
            return _token_response(0, "admin", None, env_user, "Administrator")
    else:
        # 2) database users
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, full_name, password_hash, role, ngo_id, is_active "
                "FROM users WHERE lower(username) = %s",
                (key,),
            )
            u = cur.fetchone()
        ok = verify_password(data.password, u["password_hash"] if u else DUMMY_HASH)
        if u and ok and u["is_active"]:
            _fails.pop(key, None)
            return _token_response(u["id"], u["role"], u["ngo_id"], u["username"], u["full_name"])

    count += 1
    _fails[key] = (0, time.time() + LOCK_SECONDS) if count >= MAX_FAILS else (count, 0)
    raise HTTPException(401, "Incorrect username or password.")


@router.post("/auth/register", status_code=201)
def register_donor(data: RegisterIn):
    username = data.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(422, "Username must be 3-40 characters: letters, numbers, . _ -")
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, password_hash, full_name, role) "
                "VALUES (%s, %s, %s, 'donor') RETURNING id",
                (username, hash_password(data.password), data.full_name.strip()),
            )
            cur.fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "That username is already taken.")
    return {"message": "Account created. You can sign in now."}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {k: user.get(k) for k in ("id", "username", "full_name", "role", "ngo_id")}
