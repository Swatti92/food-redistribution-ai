"""Administrator tools: accounts and NGO settings."""
from tests.conftest import PASSWORD


def test_admin_tools_are_admin_only(client, donor, ngo1):
    for headers in (donor, ngo1):
        assert client.get("/admin/users", headers=headers).status_code == 403
        assert client.get("/admin/ngos", headers=headers).status_code == 403
        assert client.post("/admin/users", json={}, headers=headers).status_code == 403
        assert client.patch("/admin/ngos/1", json={"is_active": False}, headers=headers).status_code == 403


def test_admin_creates_an_ngo_account_that_can_sign_in(client, admin):
    r = client.post("/admin/users", json={"username": "ck_staff", "password": "a-long-password-1",
                                          "full_name": "City Kitchen Staff", "role": "ngo", "ngo_id": 2}, headers=admin)
    assert r.status_code == 201
    login = client.post("/auth/login", json={"username": "ck_staff", "password": "a-long-password-1"})
    assert login.status_code == 200 and login.json()["role"] == "ngo" and login.json()["ngo_id"] == 2


def test_account_validation(client, admin):
    base = {"username": "newuser", "password": "a-long-password-1", "full_name": "N", "role": "donor"}
    assert client.post("/admin/users", json={**base, "password": "short"}, headers=admin).status_code == 422
    assert client.post("/admin/users", json={**base, "username": "bad name!"}, headers=admin).status_code == 422
    assert client.post("/admin/users", json={**base, "role": "ngo"}, headers=admin).status_code == 422          # needs ngo_id
    assert client.post("/admin/users", json={**base, "role": "ngo", "ngo_id": 999}, headers=admin).status_code == 404
    assert client.post("/admin/users", json=base, headers=admin).status_code == 201
    assert client.post("/admin/users", json=base, headers=admin).status_code == 409


def test_list_users_never_exposes_password_hashes(client, admin, donor):
    users = client.get("/admin/users", headers=admin).json()["users"]
    assert {u["username"] for u in users} >= {"asha", "boss"}
    assert all("password_hash" not in u for u in users)
    assert [u["username"] for u in client.get("/admin/users", params={"role": "donor"}, headers=admin).json()["users"]] == ["asha"]


def test_deactivate_and_reactivate(client, admin, donor):
    uid = client.get("/admin/users", params={"role": "donor"}, headers=admin).json()["users"][0]["id"]
    assert client.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get("/me", headers=donor).status_code == 401                      # immediate effect
    assert client.post("/auth/login", json={"username": "asha", "password": PASSWORD}).status_code == 401
    client.patch(f"/admin/users/{uid}", json={"is_active": True}, headers=admin)
    assert client.post("/auth/login", json={"username": "asha", "password": PASSWORD}).status_code == 200


def test_admin_cannot_lock_themselves_out(client, admin):
    me = client.get("/me", headers=admin).json()["id"]
    assert client.patch(f"/admin/users/{me}", json={"is_active": False}, headers=admin).status_code == 400


def test_password_reset(client, admin, donor):
    uid = client.get("/admin/users", params={"role": "donor"}, headers=admin).json()["users"][0]["id"]
    assert client.patch(f"/admin/users/{uid}", json={"new_password": "short"}, headers=admin).status_code == 422
    assert client.patch(f"/admin/users/{uid}", json={"new_password": "brand-new-password-9"}, headers=admin).status_code == 200
    assert client.post("/auth/login", json={"username": "asha", "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"username": "asha", "password": "brand-new-password-9"}).status_code == 200
    assert client.patch("/admin/users/99999", json={"is_active": True}, headers=admin).status_code == 404


def test_ngo_directory_and_edit(client, admin, ngo1):
    ngos = client.get("/admin/ngos", headers=admin).json()["ngos"]
    assert [n["name"] for n in ngos] == ["Helping Hands", "City Kitchen", "Small Shelter"]
    assert ngos[0]["staff_accounts"] == 1 and ngos[0]["accepted_categories"]
    assert client.patch("/admin/ngos/2", json={"is_active": False, "city": "Madurai", "efficiency": 0.7}, headers=admin).status_code == 200
    updated = {n["id"]: n for n in client.get("/admin/ngos", headers=admin).json()["ngos"]}[2]
    assert updated["is_active"] is False and updated["city"] == "Madurai" and updated["efficiency"] == 0.7
    assert client.patch("/admin/ngos/2", json={}, headers=admin).status_code == 422
    assert client.patch("/admin/ngos/2", json={"efficiency": 3}, headers=admin).status_code == 422
    assert client.patch("/admin/ngos/999", json={"is_active": True}, headers=admin).status_code == 404
