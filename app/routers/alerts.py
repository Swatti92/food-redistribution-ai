"""Urgent alerts (drive the banner and alarm) and the per-donation audit trail."""
from fastapi import APIRouter, Depends, HTTPException

from app.auth import current_user
from app.db import get_connection
from app.routers.shared import HOURS_LEFT as _HOURS_LEFT, LATEST_ASSIGNMENT as _LATEST_ASSIGNMENT

router = APIRouter(tags=["alerts"])


# ---------------------------------------------------------------- alerts

@router.get("/alerts/urgent")
def urgent_alerts(user: dict = Depends(current_user)):
    """admin: donations nobody could take. ngo: offers waiting for this NGO. donor: none."""
    if user["role"] == "donor":
        return {"count": 0, "alerts": []}
    if user["role"] == "ngo":
        where, params = "a.ngo_id = %s AND a.assignment_status = 'pending' AND d.status = 'assigned'", [user["ngo_id"]]
    else:
        where, params = (
    "d.status = 'available' "
    "AND d.unmatched_at IS NOT NULL "
    "AND d.created_at + d.time_to_expiry_hours * interval '1 hour' > now()",
    [],
)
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
