
import jwt
import os
import time

import pytest

from app.security import hash_password
from tests.conftest import PASSWORD

LEGACY_PAYLOAD = dict(
    time_to_expiry=10,
    food_quantity=30,
    ngo_capacity_available=100,
    perishability_score=2,
    estimated_delivery_time=2,
    distance_km=5,
    traffic_score=3,
    weather_risk=1,
    ngo_efficiency=0.8,
    donor_name="Walk-in",
    food_type="Bread",
)

LEGACY_CALLS = [
    ("get", "/donations", None),
    ("get", "/donations/1", None),
    ("post", "/donations", LEGACY_PAYLOAD),
    ("patch", "/donations/1/status", {"status": "cancelled"}),
    ("post", "/donations/1/assign", None),
]


def call(client, method, path, body, headers=None):
    return (
        getattr(client, method)(path, json=body, headers=headers)
        if body is not None
        else getattr(client, method)(path, headers=headers)
    )


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("method,path,body", LEGACY_CALLS)
def test_legacy_endpoints_need_login(client, method, path, body):
    assert call(client, method, path, body).status_code == 401


@pytest.mark.parametrize("method,path,body", LEGACY_CALLS)
def test_legacy_endpoints_reject_donors_and_ngos(
    client, donor, ngo1, method, path, body
):
    assert call(client, method, path, body, donor).status_code == 403
    assert call(client, method, path, body, ngo1).status_code == 403


def test_admin_keeps_full_access_to_legacy_flow(client, admin):
    created = client.post(
        "/donations",
        json=LEGACY_PAYLOAD,
        headers=admin,
    )

    assert created.status_code == 201, created.text

    result = created.json()
    did = result["donation"]["id"]

    # Legacy admin creation now automatically starts NGO matching.
    assert result["matching"]["matched"] is True
    assert result["matching"]["assignment_status"] == "pending"
    assert result["matching"]["ngo_id"] is not None

    assert result["donation"]["food_category"] == "bakery"
    assert result["donation"]["status"] == "assigned"

    assert client.get(
        "/donations",
        headers=admin,
    ).json()["count"] == 1

    assert client.get(
        f"/donations/{did}",
        headers=admin,
    ).status_code == 200

    # A second manual assignment must not create a duplicate offer.
    assigned = client.post(
        f"/donations/{did}/assign",
        headers=admin,
    )

    assert assigned.status_code == 409

    # The legacy admin status endpoint remains accessible.
    updated = client.patch(
        f"/donations/{did}/status",
        json={"status": "completed"},
        headers=admin,
    )

    assert updated.status_code == 200
    assert updated.json()["donation"]["status"] == "completed"


def test_roles_are_separated(client, donor, ngo1, admin):
    assert client.get("/ngo/incoming", headers=donor).status_code == 403
    assert client.get("/donor/my-donations", headers=ngo1).status_code == 403
    assert client.get("/admin/attention", headers=donor).status_code == 403
    assert client.get("/admin/attention", headers=ngo1).status_code == 403
    assert client.get("/admin/attention", headers=admin).status_code == 200


def test_registration_rules(client):
    ok = dict(
        username="asha",
        password="longenough1",
        full_name="Asha",
    )

    assert client.post(
        "/auth/register",
        json={**ok, "password": "short"},
    ).status_code == 422

    assert client.post(
        "/auth/register",
        json={**ok, "username": "as ha!"},
    ).status_code == 422

    assert client.post("/auth/register", json=ok).status_code == 201
    assert client.post("/auth/register", json=ok).status_code == 409
    assert client.post(
        "/auth/register",
        json={**ok, "username": "ASHA"},
    ).status_code == 409


def test_wrong_password_and_lockout(client, donor):
    assert client.post(
        "/auth/login",
        json={"username": "asha", "password": "nope-nope"},
    ).status_code == 401

    for _ in range(5):
        client.post(
            "/auth/login",
            json={"username": "ghost", "password": "x"},
        )

    assert client.post(
        "/auth/login",
        json={"username": "ghost", "password": "x"},
    ).status_code == 429


def test_bad_tokens_are_rejected(client, donor):
    token = donor["Authorization"].split()[1]

    assert client.get(
        "/me",
        headers={"Authorization": f"Bearer {token[:-3]}abc"},
    ).status_code == 401

    expired = jwt.encode(
        {"sub": "1", "role": "admin", "exp": int(time.time()) - 10},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )

    assert client.get(
        "/me",
        headers={"Authorization": f"Bearer {expired}"},
    ).status_code == 401

    forged = jwt.encode(
        {"sub": "1", "role": "admin", "exp": int(time.time()) + 600},
        "wrong-secret-" * 4,
        algorithm="HS256",
    )

    assert client.get(
        "/admin/attention",
        headers={"Authorization": f"Bearer {forged}"},
    ).status_code == 401


def test_deactivated_user_loses_access_immediately(client, donor, sql):
    assert client.get("/me", headers=donor).status_code == 200

    sql("UPDATE users SET is_active = FALSE WHERE username = 'asha'")

    assert client.get("/me", headers=donor).status_code == 401


def test_admin_defined_in_env_can_sign_in(client, monkeypatch):
    monkeypatch.setenv("APP_ADMIN_USER", "envadmin")
    monkeypatch.setenv(
        "APP_ADMIN_PASSWORD_HASH",
        hash_password(PASSWORD),
    )

    response = client.post(
        "/auth/login",
        json={"username": "envadmin", "password": PASSWORD},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"

    headers = {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }

    assert client.get(
        "/admin/attention",
        headers=headers,
    ).status_code == 200

    assert client.post(
        "/auth/login",
        json={"username": "envadmin", "password": "wrong"},
    ).status_code == 401
