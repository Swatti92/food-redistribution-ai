"""Attach the signed-in user's token to every call the dashboard makes to the API.

The legacy endpoints now require an administrator token. Instead of editing every
requests.get/post in the dashboard, this adds the header in one place.
"""
import os
from urllib.parse import urlparse

import requests
import streamlit as st

_LOCAL = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _port(u) -> int:
    return u.port or (443 if u.scheme == "https" else 80)


def _is_api_url(url) -> bool:
    base = urlparse(os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    u = urlparse(str(url))
    if not u.hostname or not base.hostname:
        return False
    same_host = u.hostname == base.hostname or (u.hostname in _LOCAL and base.hostname in _LOCAL)
    return same_host and _port(u) == _port(base)


def install_token_forwarding() -> None:
    if getattr(requests.sessions.Session, "_food_token_forwarding", False):
        return
    original = requests.sessions.Session.request

    def request(self, method, url, **kwargs):
        try:
            token = st.session_state.get("token")
        except Exception:  # called outside a Streamlit script run
            token = None
        if token and _is_api_url(url):
            headers = dict(kwargs.get("headers") or {})
            if not any(k.lower() == "authorization" for k in headers):
                headers["Authorization"] = f"Bearer {token}"
            kwargs["headers"] = headers
        return original(self, method, url, **kwargs)

    requests.sessions.Session.request = request
    requests.sessions.Session._food_token_forwarding = True
