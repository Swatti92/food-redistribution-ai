"""Apply the numbered SQL files in /migrations once each. Safe to re-run."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))
from app.db import get_connection  # noqa: E402

with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        cur.execute("SELECT filename FROM schema_migrations")
        done = {r["filename"] for r in cur.fetchall()}
    for f in sorted((ROOT / "migrations").glob("*.sql")):
        if f.name in done:
            print("already applied:", f.name)
            continue
        with conn.cursor() as cur:
            cur.execute(f.read_text(encoding="utf-8"))
            cur.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (f.name,))
        print("applied:", f.name)
print("Migrations finished.")
