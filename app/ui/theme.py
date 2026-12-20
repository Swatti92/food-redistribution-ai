import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
:root{--bg:#000;--panel:#0A0A0A;--line:#2B2B2B;--text:#FFF;--muted:#8C8C8C;--soft:#D0D0D0;}
html, body, [class*="css"], .stApp { font-family:'Space Grotesk',system-ui,sans-serif; }
.stApp { background:var(--bg); color:var(--text); }
header[data-testid="stHeader"] { background:transparent; }
.block-container { padding-top:2.2rem; max-width:1280px; }
h1,h2,h3,h4 { letter-spacing:-0.01em; color:var(--text); }
h1 { font-weight:700; border-bottom:1px solid #FFF; padding-bottom:.6rem; }
h2 { font-weight:500; border-left:3px solid #FFF; padding-left:.7rem; margin-top:2rem; }
h3 { font-weight:500; color:var(--soft); }
[data-testid="stMetric"]{ background:var(--panel); border:1px solid var(--line); border-radius:2px; padding:.9rem 1rem; }
[data-testid="stMetricValue"]{ font-family:'IBM Plex Mono',monospace; font-weight:500; }
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p { color:var(--muted); }
.stTextInput input, .stNumberInput input, .stSelectbox div[data-baseweb="select"] > div, .stTextArea textarea {
  background:var(--bg)!important; color:var(--text)!important; border:1px solid var(--line)!important; border-radius:2px!important; }
.stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus { border-color:#FFF!important; box-shadow:0 0 0 1px #FFF!important; }
label, .stSlider label { color:var(--soft)!important; }
.stSlider [role="slider"]{ background:#FFF!important; border:2px solid #000!important; }
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button{
  background:#FFF; color:#000; border:1px solid #FFF; border-radius:2px; font-weight:700; transition:background .15s,color .15s; }
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover{ background:#000; color:#FFF; border-color:#FFF; }
.stButton > button:focus-visible, .stFormSubmitButton > button:focus-visible{ outline:2px solid #FFF; outline-offset:3px; }
.stProgress > div > div > div > div { background:#FFF; }
.stProgress > div > div > div { background:var(--line); }
[data-testid="stAlert"]{ border-radius:2px; background:var(--bg); color:var(--text); border:1px solid var(--line); }
[data-testid="stAlert"] * { color:inherit; }
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]){ border:2px dashed #FFF; }
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]){ background:#FFF; color:#000; border:2px solid #FFF; font-weight:700; }
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]){ border-left:4px solid #FFF; }
[data-testid="stDataFrame"], [data-testid="stTable"]{ border:1px solid var(--line); border-radius:2px; }
[data-testid="stExpander"]{ border:1px solid var(--line); border-radius:2px; background:var(--panel); }
hr { border-color:var(--line)!important; }
section[data-testid="stSidebar"]{ background:var(--panel); border-right:1px solid var(--line); }
code, pre, kbd { font-family:'IBM Plex Mono',monospace!important; background:var(--panel)!important; color:var(--text)!important; border:1px solid var(--line); }
[data-testid="stImage"] img { border:1px solid var(--line); border-radius:2px; }
@media (prefers-reduced-motion: reduce){ *{ transition:none!important; animation:none!important; } }
</style>
"""


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
