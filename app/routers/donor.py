"""Donor portal: NGOs that need food, submit a donation, track and cancel it, personal impact."""
from typing import Literal, Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_role
from app.db import get_connection
from app.matching import close_assignment, log_event, offer_to_best, rank_ngos
from app.routers.shared import HOURS_LEFT as _HOURS_LEFT, LATEST_ASSIGNMENT as _LATEST_ASSIGNMENT

router = APIRouter(tags=["donor"])

# Values for features a donor cannot know. Replace with real inputs later
# (for example NGO coordinates -> distance_km).
DEFAULT_DISTANCE_KM = 5.0
DEFAULT_DELIVERY_HOURS = 2.0
DEFAULT_TRAFFIC = 3.0
DEFAULT_WEATHER = 1.0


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


@router.get("/donor/summary")
def donor_summary(user: dict = Depends(require_role("donor"))):
    """Numbers for the donor's "My impact" tab."""
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*) AS donations,
                   count(*) FILTER (WHERE status = 'completed') AS collected,
                   count(*) FILTER (WHERE status IN ('available', 'assigned')) AS in_progress,
                   count(*) FILTER (WHERE status = 'cancelled') AS cancelled,
                   COALESCE(sum(food_quantity_kg), 0) AS kg_offered,
                   COALESCE(sum(food_quantity_kg) FILTER (WHERE status = 'completed'), 0) AS kg_collected
            FROM donations WHERE donor_user_id = %s
            """,
            (user["id"],),
        )
        row = cur.fetchone()
    return {k: (float(v) if k.startswith("kg_") else int(v)) for k, v in row.items()}
