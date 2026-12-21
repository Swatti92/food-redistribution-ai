"""Administrator tools: exceptions the automation could not place, accounts and NGO settings."""
import re
from typing import List, Literal, Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_role
from app.db import get_connection
from app.matching import offer_to_best
from app.routers.shared import ALL_CATEGORIES, HOURS_LEFT as _HOURS_LEFT, FoodCategory
from app.security import hash_password

router = APIRouter(tags=["admin"])
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")


# ---------------------------------------------------------------- exceptions

@router.get("/admin/attention")
def admin_attention(user: dict = Depends(require_role("admin"))):
    """Only the exceptions: donations the automatic matching could not place."""
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT d.id, d.donor_name, d.food_type, d.food_category, d.food_quantity_kg, d.city,
                   d.is_urgent, d.match_attempts, d.unmatched_at, d.contact_phone,
                   {_HOURS_LEFT} AS hours_left
            FROM donations d
            WHERE d.status = 'available'
              AND d.unmatched_at IS NOT NULL
              AND d.created_at
                  + d.time_to_expiry_hours * interval '1 hour' > now()
            ORDER BY d.is_urgent DESC, d.unmatched_at
            """
        )
        rows = cur.fetchall()
    for r in rows:
        r["hours_left"] = round(float(r["hours_left"]), 1)
    return {"count": len(rows), "donations": rows}


@router.post("/admin/donations/{donation_id}/rematch")
def admin_rematch(donation_id: int, user: dict = Depends(require_role("admin"))):
    try:
        with get_connection() as conn, conn.cursor() as cur:
            offer = offer_to_best(cur, donation_id, ignore_history=True)
    except psycopg.Error:
        raise HTTPException(503, "Unable to retry matching right now.")
    if offer is None:
        raise HTTPException(409, "Still no NGO with enough capacity that accepts this food.")
    return {"message": f"Offered to {offer['ngo_name']}.", "ngo_name": offer["ngo_name"]}


# ---------------------------------------------------------------- accounts

class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=1, max_length=100)
    role: Literal["admin", "donor", "ngo"]
    ngo_id: Optional[int] = None


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: Optional[bool] = None
    new_password: Optional[str] = Field(default=None, min_length=10, max_length=128)


@router.get("/admin/users")
def list_users(role: Optional[Literal["admin", "donor", "ngo"]] = None,
               user: dict = Depends(require_role("admin"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id, u.username, u.full_name, u.role, u.ngo_id, n.name AS ngo_name,
                   u.is_active, u.created_at
            FROM users u LEFT JOIN ngos n ON n.id = u.ngo_id
            WHERE (%s::text IS NULL OR u.role = %s::text)
            ORDER BY u.created_at DESC LIMIT 500
            """,
            (role, role),
        )
        rows = cur.fetchall()
    return {"count": len(rows), "users": rows}


@router.post("/admin/users", status_code=201)
def create_user(data: UserCreate, user: dict = Depends(require_role("admin"))):
    username = data.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(422, "Username must be 3-40 characters: letters, numbers, . _ -")
    if data.role == "ngo" and data.ngo_id is None:
        raise HTTPException(422, "An NGO account needs the NGO it belongs to.")
    try:
        with get_connection() as conn, conn.cursor() as cur:
            if data.role == "ngo":
                cur.execute("SELECT 1 FROM ngos WHERE id = %s", (data.ngo_id,))
                if cur.fetchone() is None:
                    raise HTTPException(404, "That NGO does not exist.")
            cur.execute(
                "INSERT INTO users (username, password_hash, full_name, role, ngo_id) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (username, hash_password(data.password), data.full_name.strip(), data.role,
                 data.ngo_id if data.role == "ngo" else None),
            )
            new_id = cur.fetchone()["id"]
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "That username is already taken.")
    return {"message": "Account created.", "id": new_id}


@router.patch("/admin/users/{user_id}")
def update_user(user_id: int, data: UserUpdate, user: dict = Depends(require_role("admin"))):
    if data.is_active is None and data.new_password is None:
        raise HTTPException(422, "Nothing to update.")
    if data.is_active is False and user_id == user["id"]:
        raise HTTPException(400, "You cannot deactivate your own account.")
    sets, params = [], []
    if data.is_active is not None:
        sets.append("is_active = %s"); params.append(data.is_active)
    if data.new_password is not None:
        sets.append("password_hash = %s"); params.append(hash_password(data.new_password))
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = %s RETURNING id", params + [user_id])
        if cur.fetchone() is None:
            raise HTTPException(404, "User not found.")
    return {"message": "Account updated."}


# ---------------------------------------------------------------- NGO directory

class NgoAdminUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: Optional[bool] = None
    capacity_available_kg: Optional[float] = Field(default=None, ge=0, le=1000000)
    efficiency: Optional[float] = Field(default=None, ge=0, le=1)
    city: Optional[str] = Field(default=None, max_length=80)
    accepted_categories: Optional[List[FoodCategory]] = Field(default=None, max_length=5)


@router.get("/admin/ngos")
def list_ngos(user: dict = Depends(require_role("admin"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.id, n.name, n.city, n.capacity_available_kg, n.efficiency, n.is_active,
                   n.accepted_categories,
                   (SELECT count(*) FROM donation_assignments a
                     WHERE a.ngo_id = n.id AND a.assignment_status = 'pending') AS pending_offers,
                   (SELECT count(*) FROM users u WHERE u.ngo_id = n.id AND u.is_active) AS staff_accounts
            FROM ngos n ORDER BY n.id
            """
        )
        rows = cur.fetchall()
    for r in rows:
        r["capacity_available_kg"] = float(r["capacity_available_kg"] or 0)
        r["efficiency"] = float(r["efficiency"] or 0)
        r["accepted_categories"] = r["accepted_categories"] or list(ALL_CATEGORIES)
    return {"count": len(rows), "ngos": rows}


@router.patch("/admin/ngos/{ngo_id}")
def update_ngo(ngo_id: int, data: NgoAdminUpdate, user: dict = Depends(require_role("admin"))):
    sent = data.model_fields_set
    sets, params = [], []
    for field in ("is_active", "capacity_available_kg", "efficiency"):
        if field in sent and getattr(data, field) is not None:
            sets.append(f"{field} = %s"); params.append(getattr(data, field))
    if "city" in sent:
        sets.append("city = %s"); params.append((data.city or "").strip() or None)
    if "accepted_categories" in sent and data.accepted_categories is not None:
        chosen = sorted(set(data.accepted_categories))
        everything = not chosen or set(chosen) == set(ALL_CATEGORIES)
        sets.append("accepted_categories = %s"); params.append(None if everything else chosen)
    if not sets:
        raise HTTPException(422, "Nothing to update.")
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE ngos SET {', '.join(sets)} WHERE id = %s RETURNING id", params + [ngo_id])
        if cur.fetchone() is None:
            raise HTTPException(404, "NGO not found.")
    return {"message": "NGO updated."}
