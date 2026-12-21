"""Sends each signed-in role to its own app. Donors and NGOs get a dedicated screen set and the
script stops; administrators carry on to the original dashboard with extra tools on top.

Screens live in app/ui/views/ (donor, ngo, admin). Shared helpers: api_client, components, alarm.
"""
import streamlit as st

from app.ui.views import admin, donor, ngo


def route_by_role() -> None:
    role = st.session_state.get("role")
    if role == "donor":
        donor.render()
        st.stop()
    elif role == "ngo":
        ngo.render()
        st.stop()
    elif role == "admin" and st.session_state.get("token"):
        admin.render()
