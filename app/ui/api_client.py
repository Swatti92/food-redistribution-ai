"""One place that talks to the FastAPI backend on behalf of the signed-in user."""
import os

import requests
import streamlit as st


def api(method: str, path: str, **kwargs):
    """Call the API. Returns (json, None) on success or (None, "message for the user")."""
    base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    headers = {"Authorization": f"Bearer {st.session_state.get('token', '')}"}
    try:
        r = requests.request(method, base + path, headers=headers, timeout=10, **kwargs)
    except requests.RequestException:
        return None, "Cannot reach the server. Is the API running?"
    if r.status_code == 401:  # token expired or account disabled: back to the login page
        for key in ("authenticated", "token", "role"):
            st.session_state.pop(key, None)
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
