"""Donor and NGO portals, the admin exceptions panel and the urgent alarm."""
import html
import io
import math
import os
import struct
import wave

import requests
import streamlit as st

from app.ui.login import sign_out_button

NEED_LABEL = {"high": "Needs the most food", "medium": "Moderate need", "low": "Limited space left"}
CATEGORY_LABEL = {
    "cooked": "Cooked meals", "fresh produce": "Fresh produce", "packaged": "Packaged / dry goods",
    "bakery": "Bakery items", "other": "Other",
}
POLL_SECONDS = 20


def _api(method: str, path: str, **kw):
    base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    headers = {"Authorization": f"Bearer {st.session_state.get('token', '')}"}
    try:
        r = requests.request(method, base + path, headers=headers, timeout=10, **kw)
    except requests.RequestException:
        return None, "Cannot reach the server. Is the API running?"
    if r.status_code == 401:
        for k in ("authenticated", "token", "role"):
            st.session_state.pop(k, None)
        st.rerun()
    if r.ok:
        return r.json(), None
    try:
        detail = r.json().get("detail")
    except Exception:
        detail = None
    if isinstance(detail, list):
        detail = "Please check the values you entered."
    return None, detail or f"Request failed ({r.status_code})."


def _banner(text: str) -> None:
    st.markdown(
        "<div role='alert' style='background:#fff;color:#000;border:2px solid #fff;"
        "padding:.9rem 1.1rem;font-weight:700;margin:.5rem 0 1rem'>" + text + "</div>",
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def _alarm_wav(variant: int) -> bytes:
    """Three short beeps as a WAV file. `variant` makes each file different so the browser replays it."""
    rate = 22050
    frames = bytearray()
    for _ in range(3):
        for i in range(int(rate * 0.20)):
            fade = min(1.0, i / 200, (int(rate * 0.20) - i) / 200)
            frames += struct.pack("<h", int(20000 * fade * math.sin(2 * math.pi * 880 * i / rate)))
        frames += b"\x00\x00" * int(rate * 0.12)
    frames += b"\x00\x00" * int(rate * 0.01 * variant)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()


def _play_alarm(variant: int) -> None:
    # Native audio element in the page itself: allowed to autoplay once the user has clicked anywhere.
    st.markdown(
        "<style>[data-testid='stAudio']{height:0;overflow:hidden;opacity:0;margin:0}</style>",
        unsafe_allow_html=True,
    )
    st.audio(_alarm_wav(variant), format="audio/wav", autoplay=True)


@st.fragment(run_every=POLL_SECONDS)
def urgent_alarm() -> None:
    """Polls for alerts. NGO: offers waiting for a reply. Admin: donations nobody could take."""
    role = st.session_state.get("role")
    data, err = _api("GET", "/alerts/urgent")
    if err or data is None:
        return
    alerts = data["alerts"]
    n = len(alerts)
    urgent_n = sum(1 for a in alerts if a.get("is_urgent"))
    tick = st.session_state.get("_alarm_tick", 0) + 1
    st.session_state["_alarm_tick"] = tick
    prev_urgent = st.session_state.get("_alarm_prev_urgent", 0)

    if n:
        top = alerts[0]
        if role == "ngo":
            msg = f"{n} donation{'s' if n != 1 else ''} waiting for your reply" + (f" ({urgent_n} urgent)" if urgent_n else "")
        else:
            msg = f"{n} donation{'s' if n != 1 else ''} no NGO could take. Please step in" + (f" ({urgent_n} urgent)" if urgent_n else "")
        _banner(
            ("URGENT: " if urgent_n else "") + msg + ". "
            f"First: {html.escape(str(top['food_type']))}, {float(top['food_quantity_kg']):.0f} kg, "
            f"about {top['hours_left']} h left."
        )

    c1, c2, _ = st.columns([2, 2, 6])
    sound = c1.toggle("Alarm sound", value=True, key="alarm_sound")
    if c2.button("Test sound", key="alarm_test"):
        _play_alarm(0)
    elif sound and urgent_n and (urgent_n > prev_urgent or tick % 3 == 0):
        _play_alarm(tick % 7)  # rings on arrival, then repeats about once a minute until handled
    st.session_state["_alarm_prev_urgent"] = urgent_n


def _top_bar(title: str, subtitle: str) -> None:
    c1, c2 = st.columns([5, 1])
    with c1:
        st.title(title)
        st.caption(subtitle)
    with c2:
        st.write("")
        sign_out_button()


# --------------------------------------------------------------- donor

def donor_portal() -> None:
    _top_bar("Donate food", f"Signed in as {st.session_state.get('full_name', '')}")
    tab_give, tab_mine, tab_ngos = st.tabs(["Donate food", "My donations", "NGOs that need food"])

    with tab_give:
        st.write(
            "Tell us about the food. We automatically find the best NGO, alert them, and move to the "
            "next one if they cannot collect it in time."
        )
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
        if go:
            if not (food_type.strip() and city.strip() and address.strip() and phone.strip()):
                st.error("Please fill in the food, city, phone number and pickup address.")
            else:
                res, err = _api(
                    "POST", "/donor/donations",
                    json={"food_type": food_type.strip(), "food_category": category, "food_quantity_kg": qty,
                          "hours_to_expiry": hours, "perishability_score": perish, "city": city.strip(),
                          "pickup_address": address.strip(), "contact_phone": phone.strip()},
                )
                if err:
                    st.error(err)
                else:
                    if res["is_urgent"]:
                        _banner("Marked URGENT. The NGO has been alerted and has a short deadline to reply.")
                    if res["matched"]:
                        st.success(
                            f"Thank you. Donation #{res['donation_id']} was offered to {res['ngo_name']}, who have "
                            f"{res['respond_within_minutes']} minutes to reply. Track it in My donations."
                        )
                    else:
                        st.warning(
                            f"Donation #{res['donation_id']} is saved. No NGO is free right now, so our team was "
                            "alerted and we keep trying."
                        )

    with tab_mine:
        data, err = _api("GET", "/donor/my-donations")
        if err:
            st.error(err)
        elif not data["donations"]:
            st.info("You have not made any donations yet.")
        else:
            for d in data["donations"]:
                with st.container(border=True):
                    flag = "URGENT  |  " if d["is_urgent"] else ""
                    st.markdown(f"**{flag}#{d['id']}  {d['food_type']}**  |  {float(d['food_quantity_kg']):.0f} kg  |  {str(d['created_at'])[:16]}")
                    st.write(d["progress"])
                    if d["can_cancel"] and st.button("Cancel this donation", key=f"cancel_{d['id']}"):
                        _, e2 = _api("POST", f"/donor/donations/{d['id']}/cancel")
                        st.error(e2) if e2 else st.rerun()

    with tab_ngos:
        city = st.text_input("Show NGOs in my city (optional)", key="ngo_city")
        data, err = _api("GET", "/donor/ngo-recommendations", params={"city": city or None})
        if err:
            st.error(err)
        elif not data["ngos"]:
            st.info("No NGO is accepting donations right now.")
        else:
            for i, n in enumerate(data["ngos"][:8], start=1):
                with st.container(border=True):
                    st.markdown(f"**{i}. {n['name']}**  |  {NEED_LABEL[n['need_level']]}")
                    st.caption(n["reason"])


# ----------------------------------------------------------------- NGO

def ngo_portal() -> None:
    _top_bar(st.session_state.get("full_name") or "NGO dashboard", "Donations offered to your organisation")
    urgent_alarm()

    prof, err = _api("GET", "/ngo/profile")
    if prof:
        with st.expander(f"Your availability  |  {prof['capacity_available_kg']:.0f} kg free  |  {'Accepting' if prof['is_active'] else 'Paused'}"):
            with st.form("profile_form"):
                cap = st.number_input("Free capacity today (kg)", min_value=0.0, value=float(prof["capacity_available_kg"]), step=5.0)
                active = st.toggle("Accepting new donations", value=bool(prof["is_active"]))
                if st.form_submit_button("Save", width="stretch"):
                    _, e2 = _api("PUT", "/ngo/profile", json={"capacity_available_kg": cap, "is_active": active})
                    st.error(e2) if e2 else st.rerun()

    data, err = _api("GET", "/ngo/incoming")
    if err:
        st.error(err)
        return
    items = data["assignments"]
    if not items:
        st.info("No donations are waiting for you right now.")
        return
    for a in items:
        with st.container(border=True):
            flag = "URGENT  |  " if a["is_urgent"] else ""
            st.markdown(
                f"**{flag}{a['food_type']}**  |  {CATEGORY_LABEL.get(a['food_category'], 'Food')}  |  "
                f"{float(a['food_quantity_kg']):.0f} kg  |  {a['city'] or ''}"
            )
            if a["assignment_status"] == "pending":
                st.caption(f"Reply within {a['offer_minutes_left']} min, otherwise it goes to the next NGO. About {a['hours_left']} h of shelf life left.")
            else:
                st.write(f"Pickup: {a['pickup_address']}  |  Phone: {a['contact_phone']}  |  Donor: {a['donor_name']}")
            c1, c2, c3 = st.columns([1, 2, 3])
            if a["assignment_status"] == "pending":
                if c1.button("Accept", key=f"accept_{a['assignment_id']}"):
                    _, e2 = _api("POST", f"/ngo/assignments/{a['assignment_id']}/respond", json={"action": "accept"})
                    st.error(e2) if e2 else st.rerun()
                reason = c2.selectbox(
                    "Reason if declining",
                    ["No capacity", "Cannot reach in time", "No volunteers available", "Food type not suitable", "Other"],
                    key=f"reason_{a['assignment_id']}", label_visibility="collapsed",
                )
                if c3.button("Decline", key=f"decline_{a['assignment_id']}"):
                    res, e2 = _api("POST", f"/ngo/assignments/{a['assignment_id']}/respond", json={"action": "decline", "reason": reason})
                    st.error(e2) if e2 else st.rerun()
            elif c1.button("Mark collected", key=f"complete_{a['assignment_id']}"):
                _, e2 = _api("POST", f"/ngo/assignments/{a['assignment_id']}/respond", json={"action": "complete"})
                st.error(e2) if e2 else st.rerun()


# --------------------------------------------------------------- admin

@st.fragment(run_every=POLL_SECONDS)
def admin_attention() -> None:
    """Admins only handle exceptions: donations the automatic matching could not place."""
    data, err = _api("GET", "/admin/attention")
    if err or not data or not data["count"]:
        return
    with st.expander(f"Needs your attention: {data['count']} donation(s) with no NGO", expanded=True):
        for d in data["donations"]:
            c1, c2 = st.columns([5, 1])
            flag = "URGENT  |  " if d["is_urgent"] else ""
            c1.markdown(
                f"**{flag}#{d['id']} {d['food_type']}**  |  {float(d['food_quantity_kg']):.0f} kg  |  "
                f"{d['city'] or '-'}  |  {d['hours_left']} h left  |  donor {d['donor_name']} {d['contact_phone'] or ''}"
            )
            if c2.button("Retry matching", key=f"rematch_{d['id']}"):
                res, e2 = _api("POST", f"/admin/donations/{d['id']}/rematch")
                st.error(e2) if e2 else st.success(res["message"])


# -------------------------------------------------------------- router

def route_by_role() -> None:
    """Donors and NGOs get their own app and the script stops; admins carry on to the dashboard."""
    role = st.session_state.get("role")
    if role == "donor":
        donor_portal()
        st.stop()
    elif role == "ngo":
        ngo_portal()
        st.stop()
    elif role == "admin" and st.session_state.get("token"):
        urgent_alarm()
        admin_attention()
