"""Automatic matching of donations to NGOs.

Flow: rank eligible NGOs -> offer to the best one with a response deadline
(15 min urgent, 60 min otherwise) -> if declined / expired, offer to the next.
If nobody is left, the donation is flagged "unmatched" for an administrator.
"""
from typing import Optional

OFFER_MINUTES_URGENT = 15
OFFER_MINUTES_NORMAL = 60
MAX_ATTEMPTS = 4
CATEGORIES = ["cooked", "fresh produce", "packaged", "bakery", "other"]


def log_event(cur, donation_id, event, detail=None, ngo_id=None):
    cur.execute(
        "INSERT INTO donation_events (donation_id, event, detail, ngo_id) VALUES (%s, %s, %s, %s)",
        (donation_id, event, detail, ngo_id),
    )


def rank_ngos(cur, *, quantity, city=None, category=None, exclude=()):
    """Eligible NGOs, best first. Each has a score and a plain-language reason."""
    cur.execute(
        """
        SELECT n.id, n.name, n.capacity_available_kg, n.efficiency, n.city,
               (SELECT count(*) FROM donation_assignments a
                 WHERE a.ngo_id = n.id AND a.assignment_status = 'pending') AS open_offers
        FROM ngos n
        WHERE n.is_active = TRUE
          AND n.capacity_available_kg >= %s
          AND (n.accepted_categories IS NULL OR %s::text = ANY (n.accepted_categories))
          AND NOT (n.id = ANY (%s::bigint[]))
        """,
        (quantity or 0, category or "other", list(exclude)),
    )
    rows = cur.fetchall()
    if not rows:
        return []
    caps = [float(r["capacity_available_kg"] or 0) for r in rows]
    max_cap = max(caps) or 1.0
    ranked = []
    for r, cap in zip(rows, caps):
        eff = float(r["efficiency"] or 0)
        share = cap / max_cap
        if city and r["city"]:
            same = r["city"].strip().lower() == city.strip().lower()
            city_score = 1.0 if same else 0.0
        else:
            same, city_score = False, 0.5
        load = 1.0 / (1 + int(r["open_offers"]))
        score = 0.35 * city_score + 0.30 * eff + 0.20 * share + 0.15 * load
        reason = f"{cap:.0f} kg of space free, efficiency {eff:.0%}"
        if same:
            reason += ", in your city"
        ranked.append(
            {
                "ngo_id": r["id"], "name": r["name"], "city": r["city"],
                "capacity_available_kg": cap, "efficiency": eff,
                "need_level": "high" if share >= 0.66 else "medium" if share >= 0.33 else "low",
                "score": round(score, 4), "reason": reason,
            }
        )
    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked


def offer_to_best(cur, donation_id: int, *, ignore_history: bool = False) -> Optional[dict]:
    """Offer an 'available' donation to the best remaining NGO. Returns the offer or None."""
    cur.execute(
        "SELECT id, status, food_quantity_kg, food_category, city, is_urgent, match_attempts, unmatched_at "
        "FROM donations WHERE id = %s FOR UPDATE",
        (donation_id,),
    )
    d = cur.fetchone()
    if d is None or d["status"] != "available":
        return None

    if ignore_history:  # an administrator retry starts a fresh matching round
        cur.execute("UPDATE donations SET tried_since = now(), match_attempts = 0 WHERE id = %s", (donation_id,))
        d["match_attempts"] = 0
    cur.execute(
        "SELECT DISTINCT a.ngo_id FROM donation_assignments a JOIN donations x ON x.id = a.donation_id "
        "WHERE a.donation_id = %s AND (x.tried_since IS NULL OR a.assigned_at >= x.tried_since)",
        (donation_id,),
    )
    tried = [r["ngo_id"] for r in cur.fetchall()]
    attempts = d["match_attempts"]

    candidates = []
    if attempts < MAX_ATTEMPTS:
        candidates = rank_ngos(
            cur, quantity=float(d["food_quantity_kg"]), city=d["city"],
            category=d["food_category"], exclude=tried,
        )

    minutes = OFFER_MINUTES_URGENT if d["is_urgent"] else OFFER_MINUTES_NORMAL
    for c in candidates:
        # Reserve the space atomically; skip to the next NGO if someone else took it.
        cur.execute(
            "UPDATE ngos SET capacity_available_kg = capacity_available_kg - %s "
            "WHERE id = %s AND capacity_available_kg >= %s RETURNING id",
            (d["food_quantity_kg"], c["ngo_id"], d["food_quantity_kg"]),
        )
        if cur.fetchone() is None:
            continue
        cur.execute(
            "INSERT INTO donation_assignments (donation_id, ngo_id, assignment_status, offer_expires_at) "
            "VALUES (%s, %s, 'pending', now() + make_interval(mins => %s)) RETURNING id",
            (donation_id, c["ngo_id"], minutes),
        )
        assignment_id = cur.fetchone()["id"]
        cur.execute(
            "UPDATE donations SET status = 'assigned', match_attempts = %s, unmatched_at = NULL WHERE id = %s",
            (attempts + 1, donation_id),
        )
        log_event(cur, donation_id, "offered", f"Offered to {c['name']} (respond within {minutes} min)", c["ngo_id"])
        return {"assignment_id": assignment_id, "ngo_id": c["ngo_id"], "ngo_name": c["name"], "minutes": minutes}

    if d["unmatched_at"] is None:
        log_event(cur, donation_id, "unmatched", "No NGO could take this donation; an administrator was alerted")
    cur.execute("UPDATE donations SET unmatched_at = COALESCE(unmatched_at, now()) WHERE id = %s", (donation_id,))
    return None


def close_assignment(cur, assignment_id: int, new_status: str, *, donation_status="available",
                     event: str, detail: Optional[str] = None, only_if: Optional[str] = None):
    """Close an assignment, give the NGO its capacity back and set the donation's status."""
    cur.execute(
        "SELECT a.id, a.assignment_status, a.donation_id, a.ngo_id, d.food_quantity_kg "
        "FROM donation_assignments a JOIN donations d ON d.id = a.donation_id "
        "WHERE a.id = %s FOR UPDATE OF a",
        (assignment_id,),
    )
    a = cur.fetchone()
    if a is None or (only_if and a["assignment_status"] != only_if):
        return None
    cur.execute(
        "UPDATE donation_assignments SET assignment_status = %s, responded_at = now() WHERE id = %s",
        (new_status, assignment_id),
    )
    cur.execute(
        "UPDATE ngos SET capacity_available_kg = capacity_available_kg + %s WHERE id = %s",
        (a["food_quantity_kg"], a["ngo_id"]),
    )
    cur.execute("UPDATE donations SET status = %s WHERE id = %s", (donation_status, a["donation_id"]))
    log_event(cur, a["donation_id"], event, detail, a["ngo_id"])
    return a


# ------------------------------------------------------------ background sweeper

def sweep_once() -> None:
    """Expire unanswered offers (and re-offer), retry unmatched donations, match admin-created ones."""
    from app.db import get_connection

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, donation_id FROM donation_assignments "
            "WHERE assignment_status = 'pending' AND offer_expires_at IS NOT NULL AND offer_expires_at < now() "
            "ORDER BY offer_expires_at LIMIT 25 FOR UPDATE SKIP LOCKED"
        )
        for r in cur.fetchall():
            closed = close_assignment(
                cur, r["id"], "expired", event="expired",
                detail="No response in time; offering to the next NGO", only_if="pending",
            )
            if closed:
                offer_to_best(cur, r["donation_id"])

        cur.execute(
            "SELECT id FROM donations WHERE status = 'available' AND unmatched_at IS NOT NULL "
            "AND match_attempts < %s ORDER BY is_urgent DESC, unmatched_at LIMIT 25 FOR UPDATE SKIP LOCKED",
            (MAX_ATTEMPTS,),
        )
        for r in cur.fetchall():
            offer_to_best(cur, r["id"])

        # Donations typed in by an administrator after this upgrade are matched automatically too.
        cur.execute("SELECT applied_at FROM schema_migrations WHERE filename = '002_auto_matching.sql'")
        row = cur.fetchone()
        if row:
            cur.execute(
                "SELECT id FROM donations WHERE status = 'available' AND match_attempts = 0 "
                "AND unmatched_at IS NULL AND created_at >= %s AND created_at < now() - interval '10 seconds' "
                "ORDER BY created_at LIMIT 25 FOR UPDATE SKIP LOCKED",
                (row["applied_at"],),
            )
            for r in cur.fetchall():
                offer_to_best(cur, r["id"])


_sweeper_started = False


def start_sweeper(interval: int = 20) -> None:
    global _sweeper_started
    if _sweeper_started:
        return
    _sweeper_started = True
    import logging
    import threading
    import time

    def loop():
        while True:
            try:
                sweep_once()
            except Exception:
                logging.getLogger(__name__).exception("matching sweep failed")
            time.sleep(interval)

    threading.Thread(target=loop, name="match-sweeper", daemon=True).start()
