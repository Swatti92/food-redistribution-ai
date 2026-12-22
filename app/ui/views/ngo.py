"""NGO workspace: overview numbers, offers, pickups, history, impact and settings."""
import pandas as pd
import streamlit as st

from app.ui.alarm import urgent_alarm
from app.ui.api_client import api
from app.ui.components import CATEGORY_LABEL, banner, maps_url, minutes_text, phone_link, plain, top_bar

DECLINE_REASONS = ["No capacity", "Cannot reach in time", "No volunteers available", "Food type not suitable", "Other"]
OFFER_WINDOW_MINUTES = {True: 15, False: 60}   # urgent / normal, same as the matching engine


def render() -> None:
    profile, err = api("GET", "/ngo/profile")
    if err:
        st.error(err)
        return
    top_bar(profile["name"], f"{profile.get('city') or 'City not set'}  |  "
                             f"{'Accepting donations' if profile['is_active'] else 'Paused'}")
    if not profile["is_active"]:
        st.warning("Your organisation is paused, so no new donations are offered to you. Resume it in Settings.")
    urgent_alarm()

    overview, err = api("GET", "/ngo/overview")
    if err:
        st.error(err)
        return
    _kpis(overview, profile)

    tab_offers, tab_pickups, tab_history, tab_impact, tab_settings = st.tabs(
        ["Offers", "Pickups", "History", "Impact", "Settings"]
    )
    incoming, err = api("GET", "/ngo/incoming")
    items = incoming["assignments"] if incoming else []
    with tab_offers:
        _offers([a for a in items if a["assignment_status"] == "pending"], err)
    with tab_pickups:
        _pickups([a for a in items if a["assignment_status"] == "accepted"], err)
    with tab_history:
        _history()
    with tab_impact:
        _impact(overview)
    with tab_settings:
        _settings(profile)


def _kpis(o: dict, profile: dict) -> None:
    a, b, c, d = st.columns(4)
    a.metric("Waiting for your reply", o["pending_offers"],
             delta=f"{o['urgent_pending']} urgent" if o["urgent_pending"] else None, delta_color="off")
    b.metric("Pickups to do", o["active_pickups"])
    c.metric("Free capacity (kg)", f"{profile['capacity_available_kg']:.0f}")
    d.metric("Collected, last 30 days (kg)", f"{o['collected_kg_30d']:.0f}")


def _act(assignment_id: int, action: str, **extra) -> None:
    res, err = api("POST", f"/ngo/assignments/{assignment_id}/respond", json={"action": action, **extra})
    if err:
        st.error(err)
    else:
        st.toast(res["message"])
        st.rerun()


def _offers(offers: list, err) -> None:
    if err:
        st.error(err)
        return
    if not offers:
        st.info("No donations are waiting for your reply. New offers appear here and trigger the alarm if urgent.")
        return
    for a in offers:
        with st.container(border=True):
            flag = "URGENT  |  " if a["is_urgent"] else ""
            st.markdown(f"**{flag}{plain(a['food_type'])}**  |  {CATEGORY_LABEL.get(a['food_category'], 'Food')}  |  "
                        f"{float(a['food_quantity_kg']):.0f} kg  |  {plain(a['city'] or '')}")
            left = a["offer_minutes_left"] or 0
            window = OFFER_WINDOW_MINUTES[bool(a["is_urgent"])]
            st.progress(max(0.0, min(1.0, left / window)), text=f"{minutes_text(left)} left to reply")
            st.caption(f"About {a['hours_left']} h of shelf life left. Address and phone are shown after you accept.")
            c1, c2, c3 = st.columns([1, 2, 1])
            if c1.button("Accept", key=f"accept_{a['assignment_id']}", type="primary"):
                _act(a["assignment_id"], "accept")
            reason = c2.selectbox("Reason", DECLINE_REASONS, key=f"reason_{a['assignment_id']}",
                                  label_visibility="collapsed")
            if c3.button("Decline", key=f"decline_{a['assignment_id']}"):
                _act(a["assignment_id"], "decline", reason=reason)


def _pickups(pickups: list, err) -> None:
    if err:
        st.error(err)
        return
    if not pickups:
        st.info("No accepted pickups right now.")
        return
    for a in pickups:
        with st.container(border=True):
            flag = "URGENT  |  " if a["is_urgent"] else ""
            st.markdown(f"**{flag}{plain(a['food_type'])}**  |  {float(a['food_quantity_kg']):.0f} kg  |  "
                        f"about {a['hours_left']} h of shelf life left")
            st.markdown(f"Pickup: {plain(a['pickup_address'])}, {plain(a['city'] or '')}")
            st.markdown(f"Donor: {plain(a['donor_name'])}  |  Phone: {phone_link(a['contact_phone'])}")
            c1, c2, _ = st.columns([1, 1, 3])
            c1.link_button("Directions", maps_url(a["pickup_address"], a["city"] or ""))
            if c2.button("Mark collected", key=f"complete_{a['assignment_id']}", type="primary"):
                _act(a["assignment_id"], "complete")


def _history() -> None:
    choice = st.selectbox("Show", ["All", "Completed", "Declined", "Expired", "Cancelled"], key="ngo_history_filter")
    params = {} if choice == "All" else {"status": choice.lower()}
    data, err = api("GET", "/ngo/history", params=params)
    if err:
        st.error(err)
        return
    if not data["history"]:
        st.info("Nothing here yet.")
        return
    rows = [{
        "Closed": str(h["closed_at"])[:16], "Result": h["assignment_status"].capitalize(),
        "Food": h["food_type"], "Type": CATEGORY_LABEL.get(h["food_category"], "Food"),
        "Kg": float(h["food_quantity_kg"]), "Urgent": "Yes" if h["is_urgent"] else "No",
        "City": h["city"] or "", "Donor": h["donor_name"] or "-",
        "Replied in (min)": h["response_minutes"],
    } for h in data["history"]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _impact(o: dict) -> None:
    a, b, c, d = st.columns(4)
    a.metric("Food collected (kg)", f"{o['collected_kg']:.0f}")
    b.metric("Pickups completed", o["collected_count"])
    c.metric("Offers accepted", f"{o['acceptance_rate']:.0%}" if o["acceptance_rate"] is not None else "-")
    d.metric("Average reply time", f"{o['avg_response_minutes']:.0f} min" if o["avg_response_minutes"] is not None else "-")
    if not o["collected_count"]:
        st.info("Your charts appear after your first completed pickup.")
        return
    st.subheader("Food collected per week (kg)")
    weekly = pd.DataFrame(o["weekly_kg"]).set_index("week")
    st.bar_chart(weekly["kg"], color="#63a7ff")
    st.subheader("By type of food")
    st.dataframe(
        pd.DataFrame([{"Type": CATEGORY_LABEL.get(r["category"], r["category"]), "Pickups": r["pickups"], "Kg": r["kg"]}
                      for r in o["by_category"]]),
        hide_index=True, width="stretch",
    )


def _settings(profile: dict) -> None:
    st.write("Keep this up to date. Donations are matched using these settings.")
    with st.form("ngo_settings"):
        c1, c2 = st.columns(2)
        capacity = c1.number_input("Free capacity today (kg)", min_value=0.0, step=5.0,
                                   value=float(profile["capacity_available_kg"]))
        city = c2.text_input("City", value=profile.get("city") or "")
        accepted = st.multiselect(
            "Food types you accept", list(CATEGORY_LABEL), default=profile["accepted_categories"],
            format_func=CATEGORY_LABEL.get, help="Leave everything selected to accept all types of food.",
        )
        active = st.toggle("Accepting new donations", value=bool(profile["is_active"]))
        if st.form_submit_button("Save settings", width="stretch"):
            res, err = api("PUT", "/ngo/profile", json={
                "capacity_available_kg": capacity, "city": city, "accepted_categories": accepted, "is_active": active})
            if err:
                st.error(err)
            else:
                st.toast(res["message"])
                st.rerun()
