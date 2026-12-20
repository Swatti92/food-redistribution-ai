"""Role-based endpoints: auth, donor portal, NGO portal, admin exceptions and alerts.

All new; the existing /donations endpoints in app/api.py are untouched.
Donations made through the donor portal are matched to NGOs automatically.
"""
import os
import re
import time
from typing import Literal, Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import create_token, current_user, require_role
from app.db import get_connection
from app.matching import close_assignment, log_event, offer_to_best, rank_ngos, start_sweeper
from app.security import DUMMY_HASH, hash_password, verify_password

router = APIRouter()

# Values for features a donor cannot know. Replace with real inputs later
# (for example NGO coordinates -> distance_km).
DEFAULT_DISTANCE_KM = 5.0
DEFAULT_DELIVERY_HOURS = 2.0
DEFAULT_TRAFFIC = 3.0
DEFAULT_WEATHER = 1.0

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


_HOURS_LEFT = "GREATEST(d.time_to_expiry_hours - EXTRACT(EPOCH FROM (now() - d.created_at)) / 3600.0, 0)"
_LATEST_ASSIGNMENT = """
LEFT JOIN LATERAL (
    SELECT x.id, x.ngo_id, x.assignment_status, x.offer_expires_at
    FROM donation_assignments x
    WHERE x.donation_id = d.id
    ORDER BY x.assigned_at DESC, x.id DESC LIMIT 1
) a ON TRUE
LEFT JOIN ngos n ON n.id = a.ngo_id
"""


# ----------------------------------------------- NGOs that need food (info)

@router.get("/donor/ngo-recommendations")
def ngo_recommendations(
    food_quantity_kg: Optional[float] = None,
    city: Optional[str] = None,
    category: Optional[str] = None,
    user: dict = Depends(require_role("donor", "admin")),
):
    with get_connection() as conn, conn.cursor() as cur:
        ranked = rank_ngos(cur, quantity=food_quantity_kg or 0, city=city, category=category)
    return {"count": len(ranked), "ngos": ranked}


# ------------------------------------------------------ donor actions

class DonorDonation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_type: str = Field(min_length=1, max_length=100)
    food_category: Literal["cooked", "fresh produce", "packaged", "bakery", "other"]
    food_quantity_kg: float = Field(gt=0, le=100000)
    hours_to_expiry: float = Field(gt=0, le=720)
    perishability_score: int = Field(ge=1, le=3)
    city: str = Field(min_length=1, max_length=80)
    pickup_address: str = Field(min_length=5, max_length=300)
    contact_phone: str = Field(pattern=r"^[0-9+\-\s()]{7,20}$")


@router.post("/donor/donations", status_code=201)
def donor_create_donation(data: DonorDonation, user: dict = Depends(require_role("donor"))):
    from app.api import DonationInput, predict_urgency  # lazy: avoids a circular import

    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT COALESCE(MAX(capacity_available_kg), 0) AS cap, "
                "COALESCE(AVG(efficiency), 0.5) AS eff FROM ngos WHERE is_active = TRUE"
            )
            agg = cur.fetchone()
            cap, eff = float(agg["cap"]), min(max(float(agg["eff"]), 0.0), 1.0)

            probability, prediction = predict_urgency(
                DonationInput(
                    time_to_expiry=data.hours_to_expiry,
                    food_quantity=data.food_quantity_kg,
                    ngo_capacity_available=cap,
                    perishability_score=data.perishability_score,
                    estimated_delivery_time=DEFAULT_DELIVERY_HOURS,
                    distance_km=DEFAULT_DISTANCE_KM,
                    traffic_score=DEFAULT_TRAFFIC,
                    weather_risk=DEFAULT_WEATHER,
                    ngo_efficiency=eff,
                )
            )
            cur.execute(
                """
                INSERT INTO donations (
                    donor_name, food_type, time_to_expiry_hours, food_quantity_kg,
                    ngo_capacity_available_kg, perishability_score,
                    estimated_delivery_time_hours, distance_km, traffic_score,
                    weather_risk, ngo_efficiency, urgency_probability, is_urgent,
                    donor_user_id, food_category, pickup_address, contact_phone, city
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id
                """,
                (
                    user.get("full_name") or user["username"], data.food_type.strip(),
                    data.hours_to_expiry, data.food_quantity_kg, cap, data.perishability_score,
                    DEFAULT_DELIVERY_HOURS, DEFAULT_DISTANCE_KM, DEFAULT_TRAFFIC, DEFAULT_WEATHER, eff,
                    probability, bool(prediction), user["id"], data.food_category,
                    data.pickup_address.strip(), data.contact_phone.strip(), data.city.strip(),
                ),
            )
            donation_id = cur.fetchone()["id"]
            log_event(cur, donation_id, "created", "Donation submitted")
            offer = offer_to_best(cur, donation_id)
    except psycopg.Error:
        raise HTTPException(503, "Unable to save your donation right now.")

    return {
        "message": "Donation received",
        "donation_id": donation_id,
        "is_urgent": bool(prediction),
        "urgency_probability": probability,
        "matched": offer is not None,
        "ngo_name": offer["ngo_name"] if offer else None,
        "respond_within_minutes": offer["minutes"] if offer else None,
    }


def _progress(r: dict) -> str:
    st, a = r["status"], r["assignment_status"]
    if st == "cancelled":
        return "Cancelled."
    if st == "completed":
        return "Collected. Thank you for donating!"
    if a == "accepted":
        return f"Accepted by {r['ngo_name']}. They will contact you on {r['contact_phone']}."
    if a == "pending":
        m = max(int(r["offer_minutes_left"] or 0), 0)
        return (f"Offered to {r['ngo_name']}, waiting for their reply (about {m} min left). "
                "If they cannot, it goes to the next NGO automatically.")
    if r["unmatched_at"]:
        return "No NGO is free right now. We keep trying and our team has been alerted."
    return "Finding the best NGO..."


@router.get("/donor/my-donations")
def my_donations(user: dict = Depends(require_role("donor"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT d.id, d.food_type, d.food_quantity_kg, d.status, d.is_urgent, d.created_at,
                   d.contact_phone, d.unmatched_at, n.name AS ngo_name, a.assignment_status,
                   EXTRACT(EPOCH FROM (a.offer_expires_at - now())) / 60.0 AS offer_minutes_left
            FROM donations d {_LATEST_ASSIGNMENT}
            WHERE d.donor_user_id = %s
            ORDER BY d.created_at DESC LIMIT 200
            """,
            (user["id"],),
        )
        rows = cur.fetchall()
    for r in rows:
        r["progress"] = _progress(r)
        r["can_cancel"] = r["status"] in ("available", "assigned")
    return {"count": len(rows), "donations": rows}


@router.post("/donor/donations/{donation_id}/cancel")
def cancel_donation(donation_id: int, user: dict = Depends(require_role("donor"))):
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, status FROM donations WHERE id = %s AND donor_user_id = %s FOR UPDATE",
                (donation_id, user["id"]),
            )
            d = cur.fetchone()
            if d is None:
                raise HTTPException(404, "Donation not found.")
            if d["status"] not in ("available", "assigned"):
                raise HTTPException(409, f"This donation is already {d['status']}.")
            cur.execute(
                "SELECT id FROM donation_assignments WHERE donation_id = %s "
                "AND assignment_status IN ('pending', 'accepted') ORDER BY id DESC LIMIT 1",
                (donation_id,),
            )
            a = cur.fetchone()
            if a:
                close_assignment(cur, a["id"], "cancelled", donation_status="cancelled",
                                 event="cancelled", detail="Cancelled by the donor")
            else:
                cur.execute("UPDATE donations SET status = 'cancelled' WHERE id = %s", (donation_id,))
                log_event(cur, donation_id, "cancelled", "Cancelled by the donor")
    except psycopg.Error:
        raise HTTPException(503, "Unable to cancel right now.")
    return {"message": "Donation cancelled."}


# ---------------------------------------------------------------- alerts

@router.get("/alerts/urgent")
def urgent_alerts(user: dict = Depends(current_user)):
    """admin: donations nobody could take. ngo: offers waiting for this NGO. donor: none."""
    if user["role"] == "donor":
        return {"count": 0, "alerts": []}
    if user["role"] == "ngo":
        where, params = "a.ngo_id = %s AND a.assignment_status = 'pending' AND d.status = 'assigned'", [user["ngo_id"]]
    else:
        where, params = "d.status = 'available' AND d.unmatched_at IS NOT NULL", []
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT d.id, d.food_type, d.food_quantity_kg, d.urgency_probability, d.status, d.is_urgent,
                   {_HOURS_LEFT} AS hours_left, n.name AS ngo_name, a.assignment_status
            FROM donations d {_LATEST_ASSIGNMENT}
            WHERE {where}
            ORDER BY d.is_urgent DESC, d.urgency_probability DESC LIMIT 50
            """,
            params,
        )
        rows = cur.fetchall()
    for r in rows:
        r["hours_left"] = round(float(r["hours_left"]), 1)
    return {"count": len(rows), "alerts": rows}


# ------------------------------------------------------------ NGO actions

@router.get("/ngo/incoming")
def ngo_incoming(user: dict = Depends(require_role("ngo"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT a.id AS assignment_id, a.assignment_status, d.id AS donation_id, d.donor_name,
                   d.food_type, d.food_category, d.food_quantity_kg, d.is_urgent, d.urgency_probability,
                   d.city, d.pickup_address, d.contact_phone, {_HOURS_LEFT} AS hours_left,
                   EXTRACT(EPOCH FROM (a.offer_expires_at - now())) / 60.0 AS offer_minutes_left
            FROM donation_assignments a
            JOIN donations d ON d.id = a.donation_id
            WHERE a.ngo_id = %s AND a.assignment_status IN ('pending', 'accepted')
            ORDER BY d.is_urgent DESC, a.offer_expires_at ASC NULLS LAST, a.assigned_at ASC
            """,
            (user["ngo_id"],),
        )
        rows = cur.fetchall()
    for r in rows:
        r["hours_left"] = round(float(r["hours_left"]), 1)
        if r["offer_minutes_left"] is not None:
            r["offer_minutes_left"] = max(int(r["offer_minutes_left"]), 0)
        if r["assignment_status"] != "accepted":  # contact details are shared only after accepting
            r["pickup_address"] = None
            r["contact_phone"] = None
    return {"count": len(rows), "assignments": rows}


class Respond(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "decline", "complete"]
    reason: Optional[str] = Field(default=None, max_length=200)


@router.post("/ngo/assignments/{assignment_id}/respond")
def ngo_respond(assignment_id: int, data: Respond, user: dict = Depends(require_role("ngo"))):
    required = {"accept": "pending", "decline": "pending", "complete": "accepted"}[data.action]
    message = ""
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, assignment_status, donation_id, "
                "COALESCE(offer_expires_at < now(), FALSE) AS expired "
                "FROM donation_assignments WHERE id = %s AND ngo_id = %s FOR UPDATE",
                (assignment_id, user["ngo_id"]),
            )
            a = cur.fetchone()
            if a is None:
                raise HTTPException(404, "Assignment not found.")
            if a["assignment_status"] != required:
                raise HTTPException(409, f"This assignment is already {a['assignment_status']}.")
            if data.action == "accept" and a["expired"]:
                raise HTTPException(409, "This offer has expired and is being passed to another NGO.")

            if data.action == "accept":
                cur.execute(
                    "UPDATE donation_assignments SET assignment_status = 'accepted', responded_at = now() WHERE id = %s",
                    (assignment_id,),
                )
                log_event(cur, a["donation_id"], "accepted", "NGO accepted the pickup", user["ngo_id"])
                message = "Accepted. The donor's address and phone are now visible."
            elif data.action == "complete":
                cur.execute(
                    "UPDATE donation_assignments SET assignment_status = 'completed', responded_at = now() WHERE id = %s",
                    (assignment_id,),
                )
                cur.execute("UPDATE donations SET status = 'completed' WHERE id = %s", (a["donation_id"],))
                log_event(cur, a["donation_id"], "completed", "Food collected", user["ngo_id"])
                message = "Marked as collected."
            else:
                close_assignment(cur, assignment_id, "declined", event="declined",
                                 detail=data.reason or "Declined by the NGO", only_if="pending")
                nxt = offer_to_best(cur, a["donation_id"])
                message = ("Declined. It was offered to " + nxt["ngo_name"] + "." if nxt
                           else "Declined. No other NGO was free, so an administrator was alerted.")
    except psycopg.Error:
        raise HTTPException(503, "Unable to update this assignment right now.")
    return {"message": message}


class NgoProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    capacity_available_kg: float = Field(ge=0, le=1000000)
    is_active: bool


@router.get("/ngo/profile")
def ngo_profile(user: dict = Depends(require_role("ngo"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, name, city, capacity_available_kg, is_active, accepted_categories "
            "FROM ngos WHERE id = %s", (user["ngo_id"],),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(404, "NGO not found.")
    row["capacity_available_kg"] = float(row["capacity_available_kg"] or 0)
    return row


@router.put("/ngo/profile")
def ngo_update_profile(data: NgoProfileUpdate, user: dict = Depends(require_role("ngo"))):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE ngos SET capacity_available_kg = %s, is_active = %s WHERE id = %s",
            (data.capacity_available_kg, data.is_active, user["ngo_id"]),
        )
    return {"message": "Saved. Waiting donations will be matched to you automatically."}


# ---------------------------------------------------------- admin actions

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
            WHERE d.status = 'available' AND d.unmatched_at IS NOT NULL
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


@router.get("/donations/{donation_id}/events")
def donation_events(donation_id: int, user: dict = Depends(current_user)):
    with get_connection() as conn, conn.cursor() as cur:
        if user["role"] == "donor":
            cur.execute("SELECT 1 FROM donations WHERE id = %s AND donor_user_id = %s", (donation_id, user["id"]))
        elif user["role"] == "ngo":
            cur.execute("SELECT 1 FROM donation_assignments WHERE donation_id = %s AND ngo_id = %s",
                        (donation_id, user["ngo_id"]))
        else:
            cur.execute("SELECT 1 FROM donations WHERE id = %s", (donation_id,))
        if cur.fetchone() is None:
            raise HTTPException(404, "Donation not found.")
        cur.execute(
            "SELECT event, detail, created_at FROM donation_events WHERE donation_id = %s ORDER BY id",
            (donation_id,),
        )
        rows = cur.fetchall()
    return {"events": rows}


if os.getenv("DISABLE_SWEEPER") != "1":
    start_sweeper()
