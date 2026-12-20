"""JWT helpers and role guards for the FastAPI backend."""
import os
import time

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import get_connection  # also loads the project .env

TOKEN_MINUTES = 60
_bearer = HTTPBearer(auto_error=False)


def _secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(500, "Server authentication is not configured (JWT_SECRET).")
    return secret


def create_token(user_id, role: str, ngo_id, username: str) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "role": role,
        "ngo_id": ngo_id,
        "username": username,
        "iat": now,
        "exp": now + TOKEN_MINUTES * 60,
    }
    return jwt.encode(payload, _secret(), algorithm="HS256")


def current_user(creds: HTTPAuthorizationCredentials = Depends(_bearer)) -> dict:
    unauthorized = HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        p = jwt.decode(creds.credentials, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise unauthorized

    if p.get("sub") == "0":  # admin defined in .env (no database row)
        return {"id": 0, "role": "admin", "ngo_id": None, "username": p.get("username", "admin"), "full_name": None}

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, full_name, role, ngo_id, is_active FROM users WHERE id = %s",
            (int(p["sub"]),),
        )
        row = cur.fetchone()
    if row is None or not row["is_active"]:
        raise unauthorized
    return dict(row)


def require_role(*roles: str):
    def guard(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "You do not have access to this resource.")
        return user

    return guard
