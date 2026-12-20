"""Automatic matching: offers, deadlines, reassignment, exceptions and cancellation."""
from app.matching import sweep_once


def capacity(sql, ngo_id):
    return float(sql("SELECT capacity_available_kg AS c FROM ngos WHERE id = %s", (ngo_id,))[0]["c"])


def incoming(client, headers):
    return client.get("/ngo/incoming", headers=headers).json()["assignments"]


def respond(client, headers, assignment_id, action, **extra):
    return client.post(f"/ngo/assignments/{assignment_id}/respond", json={"action": action, **extra}, headers=headers)


def test_donation_is_matched_automatically_to_best_ngo(client, donate, ngo1, sql):
    result = donate()
    assert result["matched"] and result["ngo_name"] == "Helping Hands"   # same city, most capacity
    assert result["is_urgent"] and result["respond_within_minutes"] == 15
    assert capacity(sql, 1) == 170                                       # space reserved


def test_phone_is_validated(client, donor):
    from tests.conftest import DONATION
    r = client.post("/donor/donations", json={**DONATION, "contact_phone": "abc"}, headers=donor)
    assert r.status_code == 422


def test_ngo_sees_contact_only_after_accepting(client, donate, ngo1):
    donate()
    offer = incoming(client, ngo1)[0]
    assert offer["pickup_address"] is None and offer["contact_phone"] is None
    assert respond(client, ngo1, offer["assignment_id"], "accept").status_code == 200
    accepted = incoming(client, ngo1)[0]
    assert accepted["pickup_address"] == "12 Main Road, Tirupati" and accepted["contact_phone"].startswith("+91")


def test_decline_moves_offer_to_next_ngo_and_restores_capacity(client, donate, ngo1, ngo2, sql):
    donate()
    offer = incoming(client, ngo1)[0]
    r = respond(client, ngo1, offer["assignment_id"], "decline", reason="No volunteers")
    assert r.status_code == 200 and "City Kitchen" in r.json()["message"]
    assert capacity(sql, 1) == 200 and capacity(sql, 2) == 30
    assert len(incoming(client, ngo2)) == 1


def test_when_nobody_is_left_admin_gets_the_exception(client, donate, ngo1, ngo2, admin):
    donate()
    respond(client, ngo1, incoming(client, ngo1)[0]["assignment_id"], "decline")
    respond(client, ngo2, incoming(client, ngo2)[0]["assignment_id"], "decline")
    attention = client.get("/admin/attention", headers=admin).json()
    assert attention["count"] == 1
    assert client.get("/alerts/urgent", headers=admin).json()["alerts"][0]["is_urgent"]


def test_admin_retry_starts_a_fresh_round(client, donate, ngo1, ngo2, admin):
    result = donate()
    respond(client, ngo1, incoming(client, ngo1)[0]["assignment_id"], "decline")
    respond(client, ngo2, incoming(client, ngo2)[0]["assignment_id"], "decline")
    r = client.post(f"/admin/donations/{result['donation_id']}/rematch", headers=admin)
    assert r.status_code == 200 and r.json()["ngo_name"] == "Helping Hands"
    assert client.get("/admin/attention", headers=admin).json()["count"] == 0


def test_unanswered_offer_expires_and_goes_to_next_ngo(client, donate, ngo1, ngo2, sql):
    result = donate()
    sql("UPDATE donation_assignments SET offer_expires_at = now() - interval '1 minute'")
    offer = incoming(client, ngo1)[0]
    assert respond(client, ngo1, offer["assignment_id"], "accept").status_code == 409   # too late
    sweep_once()
    states = sql("SELECT assignment_status AS s, ngo_id FROM donation_assignments WHERE donation_id = %s ORDER BY id",
                 (result["donation_id"],))
    assert [s["s"] for s in states] == ["expired", "pending"] and states[-1]["ngo_id"] == 2


def test_every_step_is_in_the_audit_trail(client, donate, ngo1, donor):
    result = donate()
    respond(client, ngo1, incoming(client, ngo1)[0]["assignment_id"], "decline")
    events = [e["event"] for e in client.get(f"/donations/{result['donation_id']}/events", headers=donor).json()["events"]]
    assert events[:3] == ["created", "offered", "declined"]


def test_full_happy_path_to_collected(client, donate, ngo1, donor, sql):
    result = donate()
    aid = incoming(client, ngo1)[0]["assignment_id"]
    assert respond(client, ngo1, aid, "complete").status_code == 409        # cannot skip accept
    assert respond(client, ngo1, aid, "accept").status_code == 200
    assert respond(client, ngo1, aid, "complete").status_code == 200
    status = sql("SELECT status FROM donations WHERE id = %s", (result["donation_id"],))[0]["status"]
    assert status == "completed"
    assert "Collected" in client.get("/donor/my-donations", headers=donor).json()["donations"][0]["progress"]


def test_ngo_cannot_touch_another_ngos_offer(client, donate, ngo1, ngo2):
    donate()
    aid = incoming(client, ngo1)[0]["assignment_id"]
    assert respond(client, ngo2, aid, "accept").status_code == 404


def test_food_category_filter(client, donor, sql):
    sql("UPDATE ngos SET accepted_categories = ARRAY['packaged','bakery'], capacity_available_kg = 500 WHERE id = 3")
    cooked = client.get("/donor/ngo-recommendations", params={"food_quantity_kg": 5, "category": "cooked"}, headers=donor)
    bakery = client.get("/donor/ngo-recommendations", params={"food_quantity_kg": 5, "category": "bakery"}, headers=donor)
    assert "Small Shelter" not in [n["name"] for n in cooked.json()["ngos"]]
    assert "Small Shelter" in [n["name"] for n in bakery.json()["ngos"]]


def test_donor_can_cancel_once_and_capacity_returns(client, donate, donor, make_user, sql):
    result = donate(food_quantity_kg=10)
    assert capacity(sql, 1) == 190
    assert client.post(f"/donor/donations/{result['donation_id']}/cancel", headers=donor).status_code == 200
    assert capacity(sql, 1) == 200
    assert client.post(f"/donor/donations/{result['donation_id']}/cancel", headers=donor).status_code == 409
    other = make_user("ravi", "donor")
    assert client.post(f"/donor/donations/{result['donation_id']}/cancel", headers=other).status_code == 404


def test_no_capacity_means_unmatched_until_an_ngo_frees_space(client, donate, ngo1, admin, sql):
    sql("UPDATE ngos SET capacity_available_kg = 0")
    assert donate(food_quantity_kg=40, food_category="packaged")["matched"] is False
    assert client.get("/admin/attention", headers=admin).json()["count"] == 1
    assert client.put("/ngo/profile", json={"capacity_available_kg": 300, "is_active": True}, headers=ngo1).status_code == 200
    sweep_once()
    assert client.get("/admin/attention", headers=admin).json()["count"] == 0
    assert len(incoming(client, ngo1)) == 1


def test_paused_ngo_is_skipped(client, ngo1, donor):
    client.put("/ngo/profile", json={"capacity_available_kg": 300, "is_active": False}, headers=ngo1)
    names = [n["name"] for n in client.get("/donor/ngo-recommendations", headers=donor).json()["ngos"]]
    assert "Helping Hands" not in names


def test_donation_typed_in_by_admin_is_matched_by_the_sweeper(sql):
    sql("UPDATE schema_migrations SET applied_at = now() - interval '1 hour' WHERE filename = '002_auto_matching.sql'")
    sql("INSERT INTO donations (donor_name, food_type, food_quantity_kg, time_to_expiry_hours, urgency_probability, "
        "is_urgent, created_at) VALUES ('Walk-in', 'Bread', 5, 24, 0.1, FALSE, now() - interval '1 minute')")
    sweep_once()
    assert sql("SELECT status FROM donations WHERE donor_name = 'Walk-in'")[0]["status"] == "assigned"
