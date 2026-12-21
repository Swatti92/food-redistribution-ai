"""SQL fragments and constants shared by the role routers."""
from typing import Literal

FoodCategory = Literal["cooked", "fresh produce", "packaged", "bakery", "other"]
ALL_CATEGORIES = ["cooked", "fresh produce", "packaged", "bakery", "other"]

HOURS_LEFT = "GREATEST(d.time_to_expiry_hours - EXTRACT(EPOCH FROM (now() - d.created_at)) / 3600.0, 0)"

# The latest assignment of each donation, joined to the NGO that holds it.
LATEST_ASSIGNMENT = """
LEFT JOIN LATERAL (
    SELECT x.id, x.ngo_id, x.assignment_status, x.offer_expires_at
    FROM donation_assignments x
    WHERE x.donation_id = d.id
    ORDER BY x.assigned_at DESC, x.id DESC LIMIT 1
) a ON TRUE
LEFT JOIN ngos n ON n.id = a.ngo_id
"""
