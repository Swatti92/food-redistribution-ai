"""Automatic matching of donations to NGOs.

Flow:
1. Identify eligible NGOs.
2. Rank NGOs by location, efficiency, capacity and workload.
3. Offer the donation to the best eligible NGO.
4. If an offer is declined or expires, try the next NGO.
5. Never offer food after its actual expiry time.
6. Flag donations with no eligible NGO for administrator attention.
"""

from typing import Optional


OFFER_MINUTES_URGENT = 15
OFFER_MINUTES_NORMAL = 60
MAX_ATTEMPTS = 4

CATEGORIES = [
    "cooked",
    "fresh produce",
    "packaged",
    "bakery",
    "other",
]


def normalize_category(food_type=None, food_category=None):
    """Use a valid supplied category or infer one from the food description."""

    category = str(food_category or "").strip().lower()

    if category in CATEGORIES:
        return category

    food = str(food_type or "").strip().lower()

    if any(word in food for word in (
        "vegetable", "vegetables", "fruit", "fruits",
        "produce", "salad", "herb", "spinach",
    )):
        return "fresh produce"

    if any(word in food for word in (
        "bread", "cake", "bakery", "biscuit",
        "pastry", "muffin", "bun",
    )):
        return "bakery"

    if any(word in food for word in (
        "cooked", "curry", "rice", "meal", "cooked food",
        "prepared food", "dal", "soup", "pasta",
    )):
        return "cooked"

    if any(word in food for word in (
        "packaged", "canned", "tin", "packet",
        "bottled", "sealed",
    )):
        return "packaged"

    return "other"


def log_event(cur, donation_id, event, detail=None, ngo_id=None):
    cur.execute(
        """
        INSERT INTO donation_events
            (donation_id, event, detail, ngo_id)
        VALUES (%s, %s, %s, %s)
        """,
        (donation_id, event, detail, ngo_id),
    )


def rank_ngos(
    cur,
    *,
    quantity,
    city=None,
    category=None,
    exclude=(),
):
    """Return eligible NGOs, ranked from best to worst."""

    category = normalize_category(food_category=category)

    cur.execute(
        """
        SELECT
            n.id,
            n.name,
            n.capacity_available_kg,
            n.efficiency,
            n.city,
            (
                SELECT count(*)
                FROM donation_assignments a
                WHERE a.ngo_id = n.id
                  AND a.assignment_status = 'pending'
            ) AS open_offers
        FROM ngos n
        WHERE n.is_active = TRUE
          AND n.capacity_available_kg >= %s
          AND (
                n.accepted_categories IS NULL
                OR %s::text = ANY(n.accepted_categories)
          )
          AND NOT (n.id = ANY(%s::bigint[]))
        """,
        (quantity or 0, category, list(exclude)),
    )

    rows = cur.fetchall()

    if not rows:
        return []

    capacities = [
        float(row["capacity_available_kg"] or 0)
        for row in rows
    ]

    max_capacity = max(capacities) or 1.0

    ranked = []

    for row, capacity in zip(rows, capacities):
        efficiency = float(row["efficiency"] or 0)
        capacity_share = capacity / max_capacity

        if city and row["city"]:
            same_city = (
                row["city"].strip().lower()
                == city.strip().lower()
            )
            city_score = 1.0 if same_city else 0.0
        else:
            same_city = False
            city_score = 0.5

        workload_score = 1.0 / (
            1 + int(row["open_offers"])
        )

        score = (
            0.35 * city_score
            + 0.30 * efficiency
            + 0.20 * capacity_share
            + 0.15 * workload_score
        )

        reason = (
            f"{capacity:.0f} kg of space free, "
            f"efficiency {efficiency:.0%}"
        )

        if same_city:
            reason += ", in your city"

        ranked.append({
            "ngo_id": row["id"],
            "name": row["name"],
            "city": row["city"],
            "capacity_available_kg": capacity,
            "efficiency": efficiency,
            "need_level": (
                "high"
                if capacity_share >= 0.66
                else "medium"
                if capacity_share >= 0.33
                else "low"
            ),
            "score": round(score, 4),
            "reason": reason,
        })

    ranked.sort(
        key=lambda item: item["score"],
        reverse=True,
    )

    return ranked


def offer_to_best(
    cur,
    donation_id: int,
    *,
    ignore_history: bool = False,
) -> Optional[dict]:
    """Offer an unexpired available donation to the best remaining NGO."""

    cur.execute(
        """
        SELECT
            id,
            status,
            food_type,
            food_quantity_kg,
            food_category,
            city,
            is_urgent,
            match_attempts,
            unmatched_at,
            (
                created_at
                + time_to_expiry_hours * interval '1 hour'
                <= now()
            ) AS is_expired
        FROM donations
        WHERE id = %s
        FOR UPDATE
        """,
        (donation_id,),
    )

    donation = cur.fetchone()

    if donation is None:
        return None

    if donation["status"] != "available":
        return None

    # Never offer food that has already expired.
    if donation["is_expired"]:
        if donation["unmatched_at"] is None:
            log_event(
                cur,
                donation_id,
                "donation_expired",
                "Donation expired before an NGO could be matched.",
            )

        cur.execute(
            """
            UPDATE donations
            SET unmatched_at = COALESCE(unmatched_at, now())
            WHERE id = %s
            """,
            (donation_id,),
        )

        return None

    # Infer missing or invalid categories from the food description.
    category = normalize_category(
        food_type=donation["food_type"],
        food_category=donation["food_category"],
    )

    if donation["food_category"] != category:
        cur.execute(
            """
            UPDATE donations
            SET food_category = %s
            WHERE id = %s
            """,
            (category, donation_id),
        )

    # An administrator retry starts a fresh matching round.
    if ignore_history:
        cur.execute(
            """
            UPDATE donations
            SET tried_since = now(),
                match_attempts = 0
            WHERE id = %s
            """,
            (donation_id,),
        )

        attempts = 0
    else:
        attempts = donation["match_attempts"]

    cur.execute(
        """
        SELECT DISTINCT a.ngo_id
        FROM donation_assignments a
        JOIN donations d ON d.id = a.donation_id
        WHERE a.donation_id = %s
          AND (
                d.tried_since IS NULL
                OR a.assigned_at >= d.tried_since
          )
        """,
        (donation_id,),
    )

    tried = [
        row["ngo_id"]
        for row in cur.fetchall()
    ]

    candidates = []

    if attempts < MAX_ATTEMPTS:
        candidates = rank_ngos(
            cur,
            quantity=float(donation["food_quantity_kg"]),
            city=donation["city"],
            category=category,
            exclude=tried,
        )

    minutes = (
        OFFER_MINUTES_URGENT
        if donation["is_urgent"]
        else OFFER_MINUTES_NORMAL
    )

    for candidate in candidates:

        # Reserve NGO capacity atomically.
        cur.execute(
            """
            UPDATE ngos
            SET capacity_available_kg =
                capacity_available_kg - %s
            WHERE id = %s
              AND capacity_available_kg >= %s
            RETURNING id
            """,
            (
                donation["food_quantity_kg"],
                candidate["ngo_id"],
                donation["food_quantity_kg"],
            ),
        )

        if cur.fetchone() is None:
            continue

        cur.execute(
            """
            INSERT INTO donation_assignments
                (
                    donation_id,
                    ngo_id,
                    assignment_status,
                    offer_expires_at
                )
            VALUES (
                %s,
                %s,
                'pending',
                now() + make_interval(mins => %s)
            )
            RETURNING id
            """,
            (
                donation_id,
                candidate["ngo_id"],
                minutes,
            ),
        )

        assignment_id = cur.fetchone()["id"]

        cur.execute(
            """
            UPDATE donations
            SET status = 'assigned',
                match_attempts = %s,
                unmatched_at = NULL
            WHERE id = %s
            """,
            (attempts + 1, donation_id),
        )

        log_event(
            cur,
            donation_id,
            "offered",
            (
                f"Offered to {candidate['name']} "
                f"(respond within {minutes} min)"
            ),
            candidate["ngo_id"],
        )

        return {
            "assignment_id": assignment_id,
            "ngo_id": candidate["ngo_id"],
            "ngo_name": candidate["name"],
            "minutes": minutes,
        }

    # No eligible NGO could accept the donation.
    if donation["unmatched_at"] is None:
        log_event(
            cur,
            donation_id,
            "unmatched",
            (
                "No NGO could take this donation; "
                "an administrator was alerted."
            ),
        )

    cur.execute(
        """
        UPDATE donations
        SET unmatched_at = COALESCE(unmatched_at, now())
        WHERE id = %s
        """,
        (donation_id,),
    )

    return None


def close_assignment(
    cur,
    assignment_id: int,
    new_status: str,
    *,
    donation_status="available",
    event: str,
    detail: Optional[str] = None,
    only_if: Optional[str] = None,
):
    """Close an assignment, release reserved capacity and update the donation."""

    cur.execute(
        """
        SELECT
            a.id,
            a.assignment_status,
            a.donation_id,
            a.ngo_id,
            d.food_quantity_kg
        FROM donation_assignments a
        JOIN donations d ON d.id = a.donation_id
        WHERE a.id = %s
        FOR UPDATE OF a
        """,
        (assignment_id,),
    )

    assignment = cur.fetchone()

    if assignment is None:
        return None

    if (
        only_if
        and assignment["assignment_status"] != only_if
    ):
        return None

    cur.execute(
        """
        UPDATE donation_assignments
        SET assignment_status = %s,
            responded_at = now()
        WHERE id = %s
        """,
        (new_status, assignment_id),
    )

    cur.execute(
        """
        UPDATE ngos
        SET capacity_available_kg =
            capacity_available_kg + %s
        WHERE id = %s
        """,
        (
            assignment["food_quantity_kg"],
            assignment["ngo_id"],
        ),
    )

    cur.execute(
        """
        UPDATE donations
        SET status = %s
        WHERE id = %s
        """,
        (
            donation_status,
            assignment["donation_id"],
        ),
    )

    log_event(
        cur,
        assignment["donation_id"],
        event,
        detail,
        assignment["ngo_id"],
    )

    return assignment


# ------------------------------------------------------------
# Background matching sweeper
# ------------------------------------------------------------

def sweep_once() -> None:
    """Expire offers, retry eligible donations and match new donations."""

    from app.db import get_connection

    with get_connection() as conn, conn.cursor() as cur:

        # Close offers when either the offer deadline or the food expiry
        # has passed.
        cur.execute(
            """
            SELECT
                a.id,
                a.donation_id,
                (
                    d.created_at
                    + d.time_to_expiry_hours * interval '1 hour'
                    <= now()
                ) AS donation_expired
            FROM donation_assignments a
            JOIN donations d ON d.id = a.donation_id
            WHERE a.assignment_status = 'pending'
              AND (
                    (
                        a.offer_expires_at IS NOT NULL
                        AND a.offer_expires_at < now()
                    )
                    OR (
                        d.created_at
                        + d.time_to_expiry_hours * interval '1 hour'
                        <= now()
                    )
              )
            ORDER BY a.offer_expires_at
            LIMIT 25
            FOR UPDATE OF a SKIP LOCKED
            """
        )

        for row in cur.fetchall():

            if row["donation_expired"]:
                detail = (
                    "Donation expired before the NGO responded."
                )
            else:
                detail = (
                    "No response in time; offering to the next NGO."
                )

            closed = close_assignment(
                cur,
                row["id"],
                "expired",
                event="expired",
                detail=detail,
                only_if="pending",
            )

            if closed:
                # offer_to_best checks expiry before creating an offer.
                offer_to_best(cur, row["donation_id"])

        # Retry unmatched donations only while the food is still valid.
        cur.execute(
            """
            SELECT id
            FROM donations
            WHERE status = 'available'
              AND unmatched_at IS NOT NULL
              AND match_attempts < %s
              AND (
                    created_at
                    + time_to_expiry_hours * interval '1 hour'
                    > now()
              )
            ORDER BY is_urgent DESC, unmatched_at
            LIMIT 25
            FOR UPDATE SKIP LOCKED
            """,
            (MAX_ATTEMPTS,),
        )

        for row in cur.fetchall():
            offer_to_best(cur, row["id"])

        # Automatically match eligible administrator-created donations.
        cur.execute(
            """
            SELECT applied_at
            FROM schema_migrations
            WHERE filename = '002_auto_matching.sql'
            """
        )

        migration = cur.fetchone()

        if migration:
            cur.execute(
                """
                SELECT id
                FROM donations
                WHERE status = 'available'
                  AND match_attempts = 0
                  AND unmatched_at IS NULL
                  AND created_at >= %s
                  AND created_at < now() - interval '10 seconds'
                  AND (
                        created_at
                        + time_to_expiry_hours * interval '1 hour'
                        > now()
                  )
                ORDER BY created_at
                LIMIT 25
                FOR UPDATE SKIP LOCKED
                """,
                (migration["applied_at"],),
            )

            for row in cur.fetchall():
                offer_to_best(cur, row["id"])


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
                logging.getLogger(__name__).exception(
                    "matching sweep failed"
                )

            time.sleep(interval)

    threading.Thread(
        target=loop,
        name="match-sweeper",
        daemon=True,
    ).start()