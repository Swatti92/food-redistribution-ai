"""NGO workspace: overview numbers, history, settings. Also the donor's impact summary."""
import pytest


def respond(client, headers, assignment_id, action, **extra):
    return client.post(f"/ngo/assignments/{assignment_id}/respond", json={"action": action, **extra}, headers=headers)


def first_offer(client, headers):
    return client.get("/ngo/incoming", headers=headers).json()["assignments"][0]["assignment_id"]


def test_overview_starts_empty(client, ngo1):
    o = client.get("/ngo/overview", headers=ngo1).json()
    assert o["pending_offers"] == 0 and o["collected_kg"] == 0 and o["acceptance_rate"] is None
    assert len(o["weekly_kg"]) == 8 and o["by_category"] == []


def test_overview_counts_offers_pickups_and_collected_food(client, donate, ngo1):
    donate(food_quantity_kg=30)
    o = client.get("/ngo/overview", headers=ngo1).json()
    assert o["pending_offers"] == 1 and o["urgent_pending"] == 1
    aid = first_offer(client, ngo1)
    respond(client, ngo1, aid, "accept")
    o = client.get("/ngo/overview", headers=ngo1).json()
    assert o["pending_offers"] == 0 and o["active_pickups"] == 1
    respond(client, ngo1, aid, "complete")
    o = client.get("/ngo/overview", headers=ngo1).json()
    assert o["collected_count"] == 1 and o["collected_kg"] == 30 and o["collected_kg_30d"] == 30
    assert o["acceptance_rate"] == 1.0 and o["avg_response_minutes"] is not None
    assert o["weekly_kg"][-1]["kg"] == 30                      # collected this week
    assert o["by_category"] == [{"category": "cooked", "pickups": 1, "kg": 30.0}]


def test_response_time_is_not_overwritten_when_collected(client, donate, ngo1, sql):
    donate()
    aid = first_offer(client, ngo1)
    sql("UPDATE donation_assignments SET assigned_at = now() - interval '10 minutes'")
    respond(client, ngo1, aid, "accept")
    respond(client, ngo1, aid, "complete")
    avg = client.get("/ngo/overview", headers=ngo1).json()["avg_response_minutes"]
    assert 9.5 <= avg <= 10.5


def test_acceptance_rate_counts_declines(client, donate, ngo1, ngo2):
    donate()
    respond(client, ngo1, first_offer(client, ngo1), "decline", reason="No volunteers")
    o = client.get("/ngo/overview", headers=ngo1).json()
    assert o["acceptance_rate"] == 0.0


def test_history_hides_donor_name_unless_collected(client, donate, ngo1, ngo2):
    donate()
    respond(client, ngo1, first_offer(client, ngo1), "decline")
    declined = client.get("/ngo/history", headers=ngo1).json()["history"]
    assert declined[0]["assignment_status"] == "declined" and declined[0]["donor_name"] is None

    aid = first_offer(client, ngo2)
    respond(client, ngo2, aid, "accept"); respond(client, ngo2, aid, "complete")
    done = client.get("/ngo/history", params={"status": "completed"}, headers=ngo2).json()["history"]
    assert len(done) == 1 and done[0]["donor_name"] == "Asha K"


def test_history_is_private_to_each_ngo(client, donate, ngo1, ngo2):
    donate()
    respond(client, ngo1, first_offer(client, ngo1), "decline")
    assert client.get("/ngo/history", headers=ngo2).json()["count"] == 0


def test_history_rejects_unknown_status(client, ngo1):
    assert client.get("/ngo/history", params={"status": "pending"}, headers=ngo1).status_code == 422


def test_settings_update_only_what_is_sent(client, ngo1, sql):
    r = client.put("/ngo/profile", json={"city": "  Chennai "}, headers=ngo1)
    assert r.status_code == 200
    p = client.get("/ngo/profile", headers=ngo1).json()
    assert p["city"] == "Chennai" and p["capacity_available_kg"] == 200 and p["is_active"] is True


def test_accepted_categories_roundtrip(client, ngo1, sql):
    client.put("/ngo/profile", json={"accepted_categories": ["packaged", "bakery"]}, headers=ngo1)
    assert client.get("/ngo/profile", headers=ngo1).json()["accepted_categories"] == ["bakery", "packaged"]
    assert sql("SELECT accepted_categories FROM ngos WHERE id = 1")[0]["accepted_categories"] == ["bakery", "packaged"]
    client.put("/ngo/profile", json={"accepted_categories": []}, headers=ngo1)      # empty = accepts everything
    assert sql("SELECT accepted_categories FROM ngos WHERE id = 1")[0]["accepted_categories"] is None


def test_settings_validation(client, ngo1):
    assert client.put("/ngo/profile", json={}, headers=ngo1).status_code == 422
    assert client.put("/ngo/profile", json={"capacity_available_kg": -5}, headers=ngo1).status_code == 422
    assert client.put("/ngo/profile", json={"accepted_categories": ["junk"]}, headers=ngo1).status_code == 422


def test_ngo_endpoints_are_ngo_only(client, donor, admin):
    for path in ("/ngo/overview", "/ngo/history", "/ngo/profile", "/ngo/incoming"):
        assert client.get(path, headers=donor).status_code == 403
        assert client.get(path, headers=admin).status_code == 403


def test_donor_summary(client, donate, ngo1, donor):
    empty = client.get("/donor/summary", headers=donor).json()
    assert empty["donations"] == 0 and empty["kg_collected"] == 0
    donate(food_quantity_kg=30)
    donate(food_quantity_kg=10)
    aid = first_offer(client, ngo1)
    respond(client, ngo1, aid, "accept"); respond(client, ngo1, aid, "complete")
    s = client.get("/donor/summary", headers=donor).json()
    assert s["donations"] == 2 and s["collected"] == 1 and s["in_progress"] == 1
    assert s["kg_offered"] == 40 and s["kg_collected"] in (10, 30)
