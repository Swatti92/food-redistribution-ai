"""NGO workspace: offers, pickups, history, impact numbers and organisation settings."""
from datetime import date, timedelta
from typing import List, Literal, Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_role
from app.db import get_connection
from app.matching import close_assignment, log_event, offer_to_best
from app.routers.shared import ALL_CATEGORIES, HOURS_LEFT as _HOURS_LEFT, FoodCategory

router = APIRouter(tags=["ngo"])

WEEKS_SHOWN = 8


# ------------------------------------------------------------- offers and pickups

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
                    "UPDATE donation_assignments SET assignment_status = 'completed', completed_at = now() WHERE id = %s",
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


# ------------------------------------------------------------- history and impact

@router.get("/ngo/history")
def ngo_history(
    status: Optional[Literal["completed", "declined", "expired", "cancelled"]] = None,
    limit: int = Query(100, ge=1, le=500),
    user: dict = Depends(require_role("ngo")),
):
    where = "a.assignment_status = %s" if status else "a.assignment_status IN ('completed', 'declined', 'expired', 'cancelled')"
    params = [user["ngo_id"]] + ([status] if status else []) + [limit]
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT a.id AS assignment_id, a.assignment_status, a.assigned_at,
                   COALESCE(a.completed_at, a.responded_at, a.assigned_at) AS closed_at,
                   d.food_type, d.food_category, d.food_quantity_kg, d.is_urgent, d.city,
                   CASE WHEN a.assignment_status = 'completed' THEN d.donor_name END AS donor_name,
                   EXTRACT(EPOCH FROM (a.responded_at - a.assigned_at)) / 60.0 AS response_minutes
            FROM donation_assignments a JOIN donations d ON d.id = a.donation_id
            WHERE a.ngo_id = %s AND {where}
            ORDER BY COALESCE(a.completed_at, a.responded_at, a.assigned_at) DESC
            LIMIT %s
            """,
            params,
        )
        rows = cur.fetchall()
    for r in rows:
        if r["response_minutes"] is not None:
            r["response_minutes"] = round(float(r["response_minutes"]), 1)
    return {"count": len(rows), "history": rows}


@router.get("/ngo/overview")
def ngo_overview(user: dict = Depends(require_role("ngo"))):
    """Headline numbers, an 8-week collection chart and a breakdown by food type."""
    ngo_id = user["ngo_id"]
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE a.assignment_status = 'pending' AND d.status = 'assigned') AS pending_offers,
              count(*) FILTER (WHERE a.assignment_status = 'pending' AND d.status = 'assigned' AND d.is_urgent) AS urgent_pending,
              count(*) FILTER (WHERE a.assignment_status = 'accepted') AS active_pickups,
              count(*) FILTER (WHERE a.assignment_status = 'completed') AS collected_count,
              COALESCE(sum(d.food_quantity_kg) FILTER (WHERE a.assignment_status = 'completed'), 0) AS collected_kg,
              COALESCE(sum(d.food_quantity_kg) FILTER (WHERE a.assignment_status = 'completed'
                       AND COALESCE(a.completed_at, a.responded_at) >= now() - interval '30 days'), 0) AS collected_kg_30d,
              count(*) FILTER (WHERE a.assignment_status IN ('accepted', 'completed')) AS accepted_total,
              count(*) FILTER (WHERE a.assignment_status IN ('accepted', 'completed', 'declined', 'expired')) AS answered_total,
              avg(EXTRACT(EPOCH FROM (a.responded_at - a.assigned_at)) / 60.0)
                  FILTER (WHERE a.assignment_status IN ('accepted', 'completed', 'declined')
                          AND a.responded_at IS NOT NULL) AS avg_response_minutes
            FROM donation_assignments a JOIN donations d ON d.id = a.donation_id
            WHERE a.ngo_id = %s
            """,
            (ngo_id,),
        )
        s = cur.fetchone()

        cur.execute(
            """
            SELECT date_trunc('week', COALESCE(a.completed_at, a.responded_at))::date AS week,
                   sum(d.food_quantity_kg) AS kg
            FROM donation_assignments a JOIN donations d ON d.id = a.donation_id
            WHERE a.ngo_id = %s AND a.assignment_status = 'completed'
              AND COALESCE(a.completed_at, a.responded_at) >= now() - make_interval(weeks => %s)
            GROUP BY 1
            """,
            (ngo_id, WEEKS_SHOWN),
        )
        by_week = {r["week"]: float(r["kg"]) for r in cur.fetchall()}

        cur.execute(
            """
            SELECT COALESCE(d.food_category, 'other') AS category, count(*) AS pickups,
                   sum(d.food_quantity_kg) AS kg
            FROM donation_assignments a JOIN donations d ON d.id = a.donation_id
            WHERE a.ngo_id = %s AND a.assignment_status = 'completed'
            GROUP BY 1 ORDER BY kg DESC
            """,
            (ngo_id,),
        )
        by_category = [{"category": r["category"], "pickups": int(r["pickups"]), "kg": float(r["kg"])} for r in cur.fetchall()]

    this_monday = date.today() - timedelta(days=date.today().weekday())
    weekly = []
    for i in range(WEEKS_SHOWN - 1, -1, -1):
        week = this_monday - timedelta(weeks=i)
        weekly.append({"week": week.isoformat(), "kg": by_week.get(week, 0.0)})

    answered = int(s["answered_total"])
    return {
        "pending_offers": int(s["pending_offers"]),
        "urgent_pending": int(s["urgent_pending"]),
        "active_pickups": int(s["active_pickups"]),
        "collected_count": int(s["collected_count"]),
        "collected_kg": float(s["collected_kg"]),
        "collected_kg_30d": float(s["collected_kg_30d"]),
        "acceptance_rate": (int(s["accepted_total"]) / answered) if answered else None,
        "avg_response_minutes": round(float(s["avg_response_minutes"]), 1) if s["avg_response_minutes"] is not None else None,
        "weekly_kg": weekly,
        "by_category": by_category,
    }


# ------------------------------------------------------------- organisation settings

class NgoProfileUpdate(BaseModel):
    """Send only the fields you want to change."""
    model_config = ConfigDict(extra="forbid")
    capacity_available_kg: Optional[float] = Field(default=None, ge=0, le=1000000)
    is_active: Optional[bool] = None
    city: Optional[str] = Field(default=None, max_length=80)
    # Empty list (or all five) means "we accept every type of food".
    accepted_categories: Optional[List[FoodCategory]] = Field(default=None, max_length=5)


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
    row["accepted_categories"] = row["accepted_categories"] or list(ALL_CATEGORIES)
    return row


@router.put("/ngo/profile")
def ngo_update_profile(data: NgoProfileUpdate, user: dict = Depends(require_role("ngo"))):
    sent = data.model_fields_set
    sets, params = [], []
    if "capacity_available_kg" in sent and data.capacity_available_kg is not None:
        sets.append("capacity_available_kg = %s"); params.append(data.capacity_available_kg)
    if "is_active" in sent and data.is_active is not None:
        sets.append("is_active = %s"); params.append(data.is_active)
    if "city" in sent:
        sets.append("city = %s"); params.append((data.city or "").strip() or None)
    if "accepted_categories" in sent and data.accepted_categories is not None:
        chosen = sorted(set(data.accepted_categories))
        everything = not chosen or set(chosen) == set(ALL_CATEGORIES)
        sets.append("accepted_categories = %s"); params.append(None if everything else chosen)
    if not sets:
        raise HTTPException(422, "Nothing to update.")
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE ngos SET {', '.join(sets)} WHERE id = %s", params + [user["ngo_id"]])
    return {"message": "Saved. Waiting donations will be matched to you automatically."}
