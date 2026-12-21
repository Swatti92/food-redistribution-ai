"""Donor app: donate, follow progress, see personal impact, browse NGOs."""
import streamlit as st

from app.ui.api_client import api
from app.ui.components import CATEGORY_LABEL, NEED_LABEL, banner, plain, top_bar


def render() -> None:
    top_bar("Donate food", f"Signed in as {st.session_state.get('full_name', '')}")
    tab_give, tab_mine, tab_impact, tab_ngos = st.tabs(
        ["Donate food", "My donations", "My impact", "NGOs that need food"]
    )
    with tab_give:
        _donate_form()
    with tab_mine:
        _my_donations()
    with tab_impact:
        _impact()
    with tab_ngos:
        _ngo_list()


def _donate_form() -> None:
    st.write("Tell us about the food. We automatically find the best NGO, alert them, and move to the "
             "next one if they cannot collect it in time.")
    with st.form("donate_form"):
        c1, c2 = st.columns(2)
        food_type = c1.text_input("What food is it? (for example vegetable biryani)")
        category = c2.selectbox("Type of food", list(CATEGORY_LABEL), format_func=CATEGORY_LABEL.get)
        c3, c4, c5 = st.columns(3)
        qty = c3.number_input("Quantity (kg)", min_value=0.5, value=10.0, step=0.5)
        hours = c4.number_input("Hours until it spoils", min_value=0.5, value=6.0, step=0.5)
        perish = c5.selectbox(
            "How quickly does it spoil?", [1, 2, 3], index=1,
            format_func=lambda v: {1: "1 - Slowly (dry goods)", 2: "2 - Medium", 3: "3 - Quickly (cooked, fresh)"}[v],
        )
        c6, c7 = st.columns(2)
        city = c6.text_input("City")
        phone = c7.text_input("Phone number for pickup")
        address = st.text_area("Pickup address", height=80)
        go = st.form_submit_button("Submit donation", width="stretch")
    if not go:
        return
    if not (food_type.strip() and city.strip() and address.strip() and phone.strip()):
        st.error("Please fill in the food, city, phone number and pickup address.")
        return
    res, err = api(
        "POST", "/donor/donations",
        json={"food_type": food_type.strip(), "food_category": category, "food_quantity_kg": qty,
              "hours_to_expiry": hours, "perishability_score": perish, "city": city.strip(),
              "pickup_address": address.strip(), "contact_phone": phone.strip()},
    )
    if err:
        st.error(err)
        return
    if res["is_urgent"]:
        banner("Marked URGENT. The NGO has been alerted and has a short deadline to reply.")
    if res["matched"]:
        st.success(f"Thank you. Donation #{res['donation_id']} was offered to {res['ngo_name']}, who have "
                   f"{res['respond_within_minutes']} minutes to reply. Track it in My donations.")
    else:
        st.warning(f"Donation #{res['donation_id']} is saved. No NGO is free right now, so our team was "
                   "alerted and we keep trying.")


def _my_donations() -> None:
    data, err = api("GET", "/donor/my-donations")
    if err:
        st.error(err)
        return
    if not data["donations"]:
        st.info("You have not made any donations yet.")
        return
    for d in data["donations"]:
        with st.container(border=True):
            flag = "URGENT  |  " if d["is_urgent"] else ""
            st.markdown(f"**{flag}#{d['id']}  {plain(d['food_type'])}**  |  "
                        f"{float(d['food_quantity_kg']):.0f} kg  |  {str(d['created_at'])[:16]}")
            st.write(d["progress"])
            if d["can_cancel"] and st.button("Cancel this donation", key=f"cancel_{d['id']}"):
                _, e2 = api("POST", f"/donor/donations/{d['id']}/cancel")
                st.error(e2) if e2 else st.rerun()


def _impact() -> None:
    s, err = api("GET", "/donor/summary")
    if err:
        st.error(err)
        return
    a, b, c, d = st.columns(4)
    a.metric("Donations made", s["donations"])
    b.metric("Collected by NGOs", s["collected"])
    c.metric("Food collected (kg)", f"{s['kg_collected']:.0f}")
    d.metric("In progress", s["in_progress"])
    if s["donations"]:
        st.caption(f"You have offered {s['kg_offered']:.0f} kg in total. {s['cancelled']} cancelled.")
    else:
        st.info("Your numbers will appear here after your first donation.")


def _ngo_list() -> None:
    city = st.text_input("Show NGOs in my city (optional)", key="ngo_city")
    data, err = api("GET", "/donor/ngo-recommendations", params={"city": city or None})
    if err:
        st.error(err)
    elif not data["ngos"]:
        st.info("No NGO is accepting donations right now.")
    else:
        for i, n in enumerate(data["ngos"][:8], start=1):
            with st.container(border=True):
                st.markdown(f"**{i}. {plain(n['name'])}**  |  {NEED_LABEL[n['need_level']]}")
                st.caption(n["reason"])
