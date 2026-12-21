"""Urgent-alert banner and alarm sound (NGOs and administrators)."""
import html
import io
import math
import struct
import wave

import streamlit as st

from app.ui.api_client import api
from app.ui.components import banner

POLL_SECONDS = 20


@st.cache_data(show_spinner=False)
def _alarm_wav(variant: int) -> bytes:
    """Three short beeps as a WAV file. `variant` makes each file different so the browser replays it."""
    rate = 22050
    frames = bytearray()
    for _ in range(3):
        n = int(rate * 0.20)
        for i in range(n):
            fade = min(1.0, i / 200, (n - i) / 200)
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


def _play(variant: int) -> None:
    # A native audio element in the page itself: allowed to autoplay once the user has clicked anywhere.
    st.markdown("<style>[data-testid='stAudio']{height:0;overflow:hidden;opacity:0;margin:0}</style>",
                unsafe_allow_html=True)
    st.audio(_alarm_wav(variant), format="audio/wav", autoplay=True)


@st.fragment(run_every=POLL_SECONDS)
def urgent_alarm() -> None:
    """NGO: offers waiting for a reply. Admin: donations nobody could take. Rings for urgent ones."""
    role = st.session_state.get("role")
    data, err = api("GET", "/alerts/urgent")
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
        s = "s" if n != 1 else ""
        urgent_note = f" ({urgent_n} urgent)" if urgent_n else ""
        msg = (f"{n} donation{s} waiting for your reply{urgent_note}" if role == "ngo"
               else f"{n} donation{s} no NGO could take. Please step in{urgent_note}")
        banner(
            ("URGENT: " if urgent_n else "") + msg + ". "
            f"First: {html.escape(str(top['food_type']))}, {float(top['food_quantity_kg']):.0f} kg, "
            f"about {top['hours_left']} h left."
        )

    c1, c2, _ = st.columns([2, 2, 6])
    sound = c1.toggle("Alarm sound", value=True, key="alarm_sound")
    if c2.button("Test sound", key="alarm_test"):
        _play(0)
    elif sound and urgent_n and (urgent_n > prev_urgent or tick % 3 == 0):
        _play(tick % 7)  # rings on arrival, then about once a minute until handled
    st.session_state["_alarm_prev_urgent"] = urgent_n
