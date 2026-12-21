"""Small display helpers shared by every screen."""
import re
from urllib.parse import quote_plus

import streamlit as st

from app.ui.login import sign_out_button

CATEGORY_LABEL = {
    "cooked": "Cooked meals", "fresh produce": "Fresh produce", "packaged": "Packaged / dry goods",
    "bakery": "Bakery items", "other": "Other",
}
NEED_LABEL = {"high": "Needs the most food", "medium": "Moderate need", "low": "Limited space left"}


def plain(text) -> str:
    """Escape Markdown so user-supplied text (food names, addresses) cannot change the layout."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$])", r"\\\1", str(text or ""))


def banner(text: str) -> None:
    """High-contrast alert strip. `text` must already be safe (use html.escape for user input)."""
    st.markdown(
        "<div role='alert' style='background:#fff;color:#000;border:2px solid #fff;"
        "padding:.9rem 1.1rem;font-weight:700;margin:.5rem 0 1rem'>" + text + "</div>",
        unsafe_allow_html=True,
    )


def top_bar(title: str, subtitle: str = "") -> None:
    left, right = st.columns([5, 1])
    with left:
        st.title(title)
        if subtitle:
            st.caption(subtitle)
    with right:
        st.write("")
        sign_out_button()


def minutes_text(minutes) -> str:
    m = max(int(minutes or 0), 0)
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def maps_url(address: str, city: str = "") -> str:
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{address}, {city}".strip(", "))


def phone_link(phone: str) -> str:
    digits = re.sub(r"[^0-9+]", "", phone or "")
    return f"[{plain(phone)}](tel:{digits})" if digits else plain(phone)
