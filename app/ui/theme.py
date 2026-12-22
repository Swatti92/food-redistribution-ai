
import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&display=swap');

:root {
    --bg: #0b1120;
    --panel: #121c2e;
    --panel2: #172438;
    --border: #26364d;
    --text: #edf4fc;
    --muted: #91a3b9;
    --teal: #32d6bd;
    --blue: #63a7ff;
    --sidebar: #0e192a;
}

html, body, [class*="css"], .stApp {
    font-family: 'DM Sans', sans-serif;
}
.stApp { background: var(--bg); color: var(--text); }
header[data-testid="stHeader"] { background: rgba(11,17,32,0.95); }
.block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1500px; }

h1, h2, h3, h4 {
    font-family: 'Space Grotesk', sans-serif !important;
    color: var(--text) !important;
    letter-spacing: -0.02em;
}
h1, h2, h3 { font-weight: 700; }
p, li, label { color: var(--text); }

section[data-testid="stSidebar"] {
    background: var(--sidebar);
    border-right: 1px solid var(--border);
}
section[data-testid="stSidebar"] * { color: var(--text); }

[data-testid="stMetric"] {
    background: linear-gradient(145deg, #17263b, #111c2d);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
}
[data-testid="stMetricValue"] {
    color: #f4f8ff !important;
    font-family: 'Space Grotesk', sans-serif;
    font-weight: 700;
}
[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p { color: var(--muted) !important; }

.stTextInput input, .stNumberInput input, .stTextArea textarea,
.stDateInput input, [data-baseweb="select"] > div {
    background: #101b2d !important;
    color: var(--text) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}
.stTextInput input:focus, .stNumberInput input:focus,
.stTextArea textarea:focus, .stDateInput input:focus {
    border-color: var(--teal) !important;
    box-shadow: 0 0 0 1px var(--teal) !important;
}
label, .stSlider label { color: #cbd8e8 !important; }

div.stButton > button, div.stDownloadButton > button,
div.stFormSubmitButton > button {
    background: linear-gradient(100deg, #25bda9, #32d6bd) !important;
    color: #071923 !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    font-weight: 800 !important;
    min-height: 43px;
    transition: all .2s ease;
}
div.stButton > button:hover, div.stDownloadButton > button:hover,
div.stFormSubmitButton > button:hover {
    background: #6be5d2 !important;
    color: #071923 !important;
    transform: translateY(-1px);
}
div.stButton > button:focus-visible,
div.stFormSubmitButton > button:focus-visible {
    outline: 2px solid var(--teal);
    outline-offset: 3px;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    border-bottom: 1px solid var(--border);
}
.stTabs [data-baseweb="tab"] { color: var(--muted) !important; }
.stTabs [aria-selected="true"] {
    color: var(--teal) !important;
    border-bottom-color: var(--teal) !important;
}

[data-testid="stAlert"] {
    border-radius: 12px;
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
}
[data-testid="stAlert"] * { color: inherit; }

[data-testid="stExpander"] {
    border: 1px solid var(--border);
    border-radius: 14px;
    background: var(--panel);
}
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
}
.stProgress > div > div > div > div { background: var(--teal); }
.stProgress > div > div > div { background: var(--border); }
.stSlider [role="slider"] {
    background: var(--teal) !important;
    border: 2px solid var(--bg) !important;
}

[data-testid="stVegaLiteChart"], [data-testid="stPlotlyChart"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 8px;
}
code, pre, kbd {
    font-family: 'IBM Plex Mono', monospace !important;
    background: var(--panel) !important;
    color: var(--teal) !important;
    border: 1px solid var(--border);
    border-radius: 6px;
}
hr { border-color: var(--border) !important; }
a { color: var(--blue) !important; }

[data-testid="stImage"] img {
    border: 1px solid var(--border);
    border-radius: 14px;
}
@media (prefers-reduced-motion: reduce) {
    * { transition: none !important; animation: none !important; }
}
</style>
"""


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
