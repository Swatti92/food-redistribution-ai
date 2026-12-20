"""Insert a few demo NGOs into an EMPTY ngos table (for demos and the Docker quickstart).

    python scripts/seed_demo.py
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.db import get_connection  # noqa: E402

# name, city, free capacity kg, efficiency, accepted categories (None = everything)
DEMO_NGOS = [
    ("Helping Hands Foundation", "Tirupati", 300, 0.92, None),
    ("City Kitchen Trust", "Tirupati", 120, 0.85, None),
    ("Evening Shelter", "Chennai", 60, 0.90, ["packaged", "bakery"]),
    ("Green Basket Collective", "Chennai", 200, 0.80, ["fresh produce", "packaged"]),
]

with get_connection() as conn, conn.cursor() as cur:
    cur.execute("SELECT count(*) AS n FROM ngos")
    if cur.fetchone()["n"]:
        print("The ngos table already has data, so nothing was inserted.")
        sys.exit(0)
    for name, city, cap, eff, cats in DEMO_NGOS:
        cur.execute(
            "INSERT INTO ngos (name, city, capacity_available_kg, efficiency, accepted_categories) "
            "VALUES (%s, %s, %s, %s, %s)",
            (name, city, cap, eff, cats),
        )
    print(f"Inserted {len(DEMO_NGOS)} demo NGOs.")
