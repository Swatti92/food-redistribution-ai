"""Test setup.

Tests run against a SEPARATE database whose name must end in "_test", so they can
never touch real data. The database is rebuilt from tests/base_schema.sql plus the
numbered files in /migrations, exactly like a new installation.

Before running: python main.py   (trains the model the API loads)
"""
import os
import sys
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DISABLE_SWEEPER"] = "1"

import app.db  # noqa: E402  (loads .env, which may point at the real database)
from app.db import get_connection  # noqa: E402
from app.security import hash_password  # noqa: E402

TEST_DB = os.getenv("TEST_DB_NAME", "food_rescue_test")
if not TEST_DB.endswith("_test"):
    raise RuntimeError("TEST_DB_NAME must end with _test so the tests can never touch real data.")
os.environ["DB_NAME"] = TEST_DB  # override whatever .env said
for var in ("APP_ADMIN_USER", "APP_ADMIN_PASSWORD_HASH"):
    os.environ.pop(var, None)
if len(os.environ.get("JWT_SECRET", "")) < 32:
    os.environ["JWT_SECRET"] = "test-only-secret-" + "x" * 32

if not (ROOT / "artifacts" / "models" / "model.pkl").exists():
    pytest.exit("Trained model missing. Run `python main.py` first.", returncode=2)

PASSWORD = "correct-horse-1"


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
        user=os.getenv("DB_USER", "postgres"), password=os.getenv("DB_PASSWORD", ""),
        dbname="postgres", autocommit=True,
    ) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,)).fetchone():
            admin.execute(f'CREATE DATABASE "{TEST_DB}"')
    with get_connection() as conn:
        assert conn.execute("SELECT current_database() AS d").fetchone()["d"] == TEST_DB
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute((ROOT / "tests" / "base_schema.sql").read_text(encoding="utf-8"))
        conn.execute("CREATE TABLE schema_migrations (filename TEXT PRIMARY KEY, "
                     "applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        for f in sorted((ROOT / "migrations").glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (f.name,))


@pytest.fixture(autouse=True)
def fresh_data():
    from app.routers import portal
    portal._fails.clear()
    with get_connection() as conn:
        conn.execute("TRUNCATE donation_events, donation_assignments, donations, users, ngos RESTART IDENTITY CASCADE")
        conn.execute(
            "INSERT INTO ngos (name, capacity_available_kg, efficiency, city) VALUES "
            "('Helping Hands', 200, 0.9, 'Tirupati'), ('City Kitchen', 60, 0.8, 'Chennai'), "
            "('Small Shelter', 20, 0.95, 'Chennai')"
        )


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.api import app
    return TestClient(app)


def run_sql(sql, params=()):
    with get_connection() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else None


@pytest.fixture
def sql():
    return run_sql


@pytest.fixture
def make_user(client):
    def _make(username, role, ngo_id=None, full_name=None):
        run_sql(
            "INSERT INTO users (username, password_hash, full_name, role, ngo_id) VALUES (%s,%s,%s,%s,%s)",
            (username, hash_password(PASSWORD), full_name or username, role, ngo_id),
        )
        r = client.post("/auth/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _make


@pytest.fixture
def donor(make_user):
    return make_user("asha", "donor", full_name="Asha K")


@pytest.fixture
def admin(make_user):
    return make_user("boss", "admin")


@pytest.fixture
def ngo1(make_user):
    return make_user("hh", "ngo", ngo_id=1, full_name="Helping Hands")


@pytest.fixture
def ngo2(make_user):
    return make_user("ck", "ngo", ngo_id=2, full_name="City Kitchen")


DONATION = dict(
    food_type="Cooked rice", food_category="cooked", food_quantity_kg=30, hours_to_expiry=3,
    perishability_score=3, city="Tirupati", pickup_address="12 Main Road, Tirupati",
    contact_phone="+91 98765 43210",
)


@pytest.fixture
def donate(client, donor):
    def _donate(**overrides):
        r = client.post("/donor/donations", json={**DONATION, **overrides}, headers=donor)
        assert r.status_code == 201, r.text
        return r.json()
    return _donate
