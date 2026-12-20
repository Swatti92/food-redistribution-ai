"""Login / sign-up gate for the Streamlit app.

Sign-in goes through the FastAPI backend (/auth/login), which returns a role:
admin, donor or ngo. If the API is down, the admin defined in .env can still
sign in (without live alerts).

Environment variables (.env):
  AUTH_ENABLED             "true" to require login (default: off)
  API_BASE_URL             default http://127.0.0.1:8000
  APP_ADMIN_USER / APP_ADMIN_PASSWORD_HASH   admin account (see scripts/hash_password.py)
"""
import os
import time
from pathlib import Path

import requests
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from app.security import hash_password, verify_password  # noqa: F401  (re-exported)

HERO_IMAGE = Path(__file__).resolve().parent / "assets" / "login_hero.png"
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 60


def _api_url() -> str:
    return os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def _auth_enabled() -> bool:
    return os.getenv("AUTH_ENABLED", "false").strip().lower() == "true"


def _hide_chrome() -> None:
    st.markdown(
        "<style>[data-testid='stSidebar'],[data-testid='collapsedControl']{display:none}"
        ".block-container{padding-top:1.5rem}</style>",
        unsafe_allow_html=True,
    )


def _start_session(username, role, token=None, ngo_id=None, full_name=None) -> None:
    st.session_state.update(
        authenticated=True, user=username, role=role, token=token,
        ngo_id=ngo_id, full_name=full_name or username, _fails=0,
    )


def _env_admin_ok(username: str, password: str) -> bool:
    user = os.getenv("APP_ADMIN_USER", "")
    stored = os.getenv("APP_ADMIN_PASSWORD_HASH", "")
    return bool(user and stored and username == user and verify_password(password, stored))


def _sign_in(username: str, password: str):
    """Return (ok, message)."""
    try:
        r = requests.post(
            f"{_api_url()}/auth/login",
            json={"username": username, "password": password},
            timeout=10,
        )
    except requests.RequestException:
        if _env_admin_ok(username, password):  # API down: admin can still enter
            _start_session(username, "admin")
            return True, ""
        return False, "Cannot reach the server. Please try again shortly."
    if r.status_code == 200:
        d = r.json()
        _start_session(d["username"], d["role"], d["access_token"], d.get("ngo_id"), d.get("full_name"))
        return True, ""
    if r.status_code == 429:
        return False, "Too many failed attempts. Try again in a minute."
    return False, "Incorrect username or password."


def _register(full_name: str, username: str, password: str):
    try:
        r = requests.post(
            f"{_api_url()}/auth/register",
            json={"full_name": full_name, "username": username, "password": password},
            timeout=10,
        )
    except requests.RequestException:
        return False, "Cannot reach the server. Please try again shortly."
    if r.status_code == 201:
        return True, "Account created. Open the Sign in tab to continue."
    try:
        detail = r.json().get("detail")
    except Exception:
        detail = None
    if isinstance(detail, list):
        detail = "Please check your details (password needs at least 8 characters)."
    return False, detail or "Could not create the account."


def _render_login() -> None:
    _hide_chrome()
    left, right = st.columns([1, 1], gap="large")
    with left:
        if HERO_IMAGE.exists():
            st.image(str(HERO_IMAGE), width="stretch")
    with right:
        st.write("")
        st.title("Food Redistribution AI")
        st.write("Donors, partner NGOs and administrators sign in here.")
        tab_in, tab_up = st.tabs(["Sign in", "Create donor account"])

        with tab_in:
            locked_for = int(st.session_state.get("_lock_until", 0) - time.time())
            if locked_for > 0:
                st.warning(f"Too many failed attempts. Try again in {locked_for} seconds.")
            else:
                with st.form("login_form"):
                    username = st.text_input("Username", autocomplete="username")
                    password = st.text_input("Password", type="password", autocomplete="current-password")
                    submitted = st.form_submit_button("Sign in", width="stretch")
                if submitted:
                    ok, msg = _sign_in(username.strip(), password)
                    if ok:
                        st.rerun()
                    fails = st.session_state.get("_fails", 0) + 1
                    st.session_state["_fails"] = fails
                    if fails >= MAX_ATTEMPTS:
                        st.session_state["_lock_until"] = time.time() + LOCKOUT_SECONDS
                        st.session_state["_fails"] = 0
                        st.warning(f"Too many failed attempts. Try again in {LOCKOUT_SECONDS} seconds.")
                    else:
                        st.error(msg)

        with tab_up:
            with st.form("signup_form"):
                full_name = st.text_input("Full name or organisation")
                new_user = st.text_input("Choose a username")
                new_pw = st.text_input("Choose a password (8+ characters)", type="password")
                new_pw2 = st.text_input("Repeat password", type="password")
                created = st.form_submit_button("Create account", width="stretch")
            if created:
                if not (full_name.strip() and new_user.strip() and new_pw):
                    st.error("Please fill in every field.")
                elif new_pw != new_pw2:
                    st.error("Passwords do not match.")
                else:
                    ok, msg = _register(full_name, new_user.strip(), new_pw)
                    (st.success if ok else st.error)(msg)
        st.caption("NGO accounts are created by an administrator.")


def sign_out_button(label: str = "Sign out") -> None:
    if st.button(label, width="stretch"):
        for k in ("authenticated", "user", "role", "token", "ngo_id", "full_name", "_alarm_prev"):
            st.session_state.pop(k, None)
        st.rerun()


def require_login() -> None:
    """Stop the script until the user has signed in."""
    if not _auth_enabled():
        return
    if st.session_state.get("authenticated"):
        if st.session_state.get("role") == "admin":
            with st.sidebar:
                st.write(f"Signed in as **{st.session_state.get('user', '')}**")
                sign_out_button()
        return
    _render_login()
    st.stop()
