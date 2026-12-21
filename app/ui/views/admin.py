"""Administrator extras shown above the original dashboard: exceptions, NGO directory and accounts."""
import pandas as pd
import streamlit as st

from app.ui.alarm import POLL_SECONDS, urgent_alarm
from app.ui.api_client import api
from app.ui.components import CATEGORY_LABEL, plain

ROLES = ["ngo", "donor", "admin"]


def render() -> None:
    urgent_alarm()
    _attention()
    if st.toggle("Administration: NGOs and accounts", key="show_admin_tools"):
        tab_ngos, tab_users = st.tabs(["NGO directory", "Accounts"])
        with tab_ngos:
            _ngo_directory()
        with tab_users:
            _accounts()


@st.fragment(run_every=POLL_SECONDS)
def _attention() -> None:
    """Admins only handle exceptions: donations the automatic matching could not place."""
    data, err = api("GET", "/admin/attention")
    if err or not data or not data["count"]:
        return
    with st.expander(f"Needs your attention: {data['count']} donation(s) with no NGO", expanded=True):
        for d in data["donations"]:
            c1, c2 = st.columns([5, 1])
            flag = "URGENT  |  " if d["is_urgent"] else ""
            c1.markdown(
                f"**{flag}#{d['id']} {plain(d['food_type'])}**  |  {float(d['food_quantity_kg']):.0f} kg  |  "
                f"{plain(d['city'] or '-')}  |  {d['hours_left']} h left  |  "
                f"donor {plain(d['donor_name'])} {plain(d['contact_phone'] or '')}"
            )
            if c2.button("Retry matching", key=f"rematch_{d['id']}"):
                res, e2 = api("POST", f"/admin/donations/{d['id']}/rematch")
                st.error(e2) if e2 else st.success(res["message"])


def _ngo_directory() -> None:
    data, err = api("GET", "/admin/ngos")
    if err:
        st.error(err)
        return
    ngos = data["ngos"]
    st.dataframe(pd.DataFrame([{
        "ID": n["id"], "NGO": n["name"], "City": n["city"] or "-", "Free kg": n["capacity_available_kg"],
        "Efficiency": n["efficiency"], "Active": "Yes" if n["is_active"] else "No",
        "Waiting offers": n["pending_offers"], "Staff accounts": n["staff_accounts"],
    } for n in ngos]), hide_index=True, width="stretch")
    if not ngos:
        return
    pick = st.selectbox("Edit an NGO", ngos, format_func=lambda n: f"{n['id']}: {n['name']}", key="admin_pick_ngo")
    with st.form(f"edit_ngo_{pick['id']}"):
        c1, c2, c3 = st.columns(3)
        city = c1.text_input("City", value=pick["city"] or "")
        capacity = c2.number_input("Free capacity (kg)", min_value=0.0, step=5.0, value=pick["capacity_available_kg"])
        efficiency = c3.slider("Efficiency", 0.0, 1.0, float(pick["efficiency"]), 0.01)
        accepted = st.multiselect("Food types accepted", list(CATEGORY_LABEL), default=pick["accepted_categories"],
                                  format_func=CATEGORY_LABEL.get)
        active = st.toggle("Active", value=bool(pick["is_active"]))
        if st.form_submit_button("Save NGO", width="stretch"):
            res, e2 = api("PATCH", f"/admin/ngos/{pick['id']}", json={
                "city": city, "capacity_available_kg": capacity, "efficiency": efficiency,
                "accepted_categories": accepted, "is_active": active})
            st.error(e2) if e2 else (st.toast(res["message"]), st.rerun())


def _accounts() -> None:
    role = st.selectbox("Show accounts", ["all"] + ROLES, key="admin_user_filter")
    data, err = api("GET", "/admin/users", params={} if role == "all" else {"role": role})
    if err:
        st.error(err)
        return
    users = data["users"]
    st.dataframe(pd.DataFrame([{
        "ID": u["id"], "Username": u["username"], "Name": u["full_name"] or "", "Role": u["role"],
        "NGO": u["ngo_name"] or "-", "Active": "Yes" if u["is_active"] else "No", "Created": str(u["created_at"])[:10],
    } for u in users]), hide_index=True, width="stretch")

    st.subheader("Create an account")
    ngos, _ = api("GET", "/admin/ngos")
    ngo_options = ngos["ngos"] if ngos else []
    with st.form("create_user", clear_on_submit=True):
        c1, c2 = st.columns(2)
        username = c1.text_input("Username")
        full_name = c2.text_input("Full name")
        c3, c4 = st.columns(2)
        new_role = c3.selectbox("Role", ROLES)
        ngo = c4.selectbox("NGO (for NGO accounts)", ngo_options, format_func=lambda n: f"{n['id']}: {n['name']}") if ngo_options else None
        password = st.text_input("Temporary password (10+ characters)", type="password")
        if st.form_submit_button("Create account", width="stretch"):
            res, e2 = api("POST", "/admin/users", json={
                "username": username.strip(), "full_name": full_name.strip(), "role": new_role,
                "password": password, "ngo_id": ngo["id"] if (ngo and new_role == "ngo") else None})
            st.error(e2) if e2 else st.success(res["message"])

    if users:
        st.subheader("Manage an account")
        target = st.selectbox("Account", users, format_func=lambda u: f"{u['id']}: {u['username']} ({u['role']})", key="admin_pick_user")
        c1, c2 = st.columns(2)
        label = "Deactivate" if target["is_active"] else "Reactivate"
        if c1.button(f"{label} {target['username']}", key="toggle_user"):
            res, e2 = api("PATCH", f"/admin/users/{target['id']}", json={"is_active": not target["is_active"]})
            st.error(e2) if e2 else (st.toast(res["message"]), st.rerun())
        with c2.form("reset_pw", clear_on_submit=True):
            new_pw = st.text_input("New password (10+ characters)", type="password")
            if st.form_submit_button("Reset password"):
                res, e2 = api("PATCH", f"/admin/users/{target['id']}", json={"new_password": new_pw})
                st.error(e2) if e2 else st.success(res["message"])
