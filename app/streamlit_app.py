
import sys
import json
from pathlib import Path

import requests
import pandas as pd
import streamlit as st

# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

API_URL = "http://127.0.0.1:8000"
METRICS_FILE = BASE_DIR / "artifacts" / "reports" / "final_metrics.json"
FEATURE_IMAGE = BASE_DIR / "artifacts" / "plots" / "feature_importance.png"

st.set_page_config(
    page_title="FoodRescue AI | Operations",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)
from app.ui.theme import apply_theme
from app.ui.login import require_login
apply_theme()
require_login()
from app.ui.api_auth import install_token_forwarding
install_token_forwarding()
from app.ui.portals import route_by_role
route_by_role()
# --------------------------------------------------
# PREMIUM DARK THEME
# --------------------------------------------------
st.markdown("""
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
}

.stApp {
    background: var(--bg);
    color: var(--text);
    font-family: 'DM Sans', sans-serif;
}

[data-testid="stHeader"] {
    background: rgba(11,17,32,0.95);
}

[data-testid="stSidebar"] {
    background: #0e192a;
    border-right: 1px solid var(--border);
}

[data-testid="stSidebar"] * {
    color: var(--text);
}

h1, h2, h3 {
    font-family: 'Space Grotesk', sans-serif !important;
    color: var(--text) !important;
}

p, label, span {
    color: inherit;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1500px;
}

.hero {
    background: linear-gradient(115deg, #142b3b 0%, #153b43 55%, #12302f 100%);
    border: 1px solid #285a5c;
    padding: 30px 34px;
    border-radius: 20px;
    margin-bottom: 25px;
}

.hero h1 {
    font-size: 32px;
    margin-bottom: 8px;
}

.hero p {
    color: #b5d2d4;
    margin-bottom: 0;
    font-size: 15px;
}

.eyebrow {
    color: var(--teal);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 2px;
    text-transform: uppercase;
}

.metric-card {
    background: linear-gradient(145deg, #17263b, #111c2d);
    border: 1px solid var(--border);
    padding: 20px;
    border-radius: 16px;
    min-height: 125px;
}

.metric-label {
    color: var(--muted);
    font-size: 13px;
    font-weight: 600;
}

.metric-value {
    color: #f4f8ff;
    font-family: 'Space Grotesk', sans-serif;
    font-size: 29px;
    font-weight: 700;
    margin-top: 10px;
}

.metric-note {
    color: var(--teal);
    font-size: 12px;
    margin-top: 4px;
}

.section-label {
    color: var(--teal);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.7px;
    margin-bottom: 5px;
}

.panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 20px;
}

div.stButton > button {
    background: linear-gradient(100deg, #25bda9, #32d6bd);
    color: #071923;
    border: none;
    border-radius: 10px;
    font-weight: 800;
    min-height: 43px;
}

div.stButton > button:hover {
    background: #6be5d2;
    color: #071923;
    border: none;
}

div[data-testid="stForm"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 22px;
}

[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 14px;
}

[data-testid="stDataFrame"] {
    border: 1px solid var(--border);
    border-radius: 12px;
}

.stProgress > div > div > div {
    background-color: var(--teal);
}

hr {
    border-color: var(--border);
}

.small-muted {
    color: var(--muted);
    font-size: 13px;
}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# API HELPERS
# --------------------------------------------------
def api_get(endpoint):
    response = requests.get(
        f"{API_URL}{endpoint}",
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def api_post(endpoint, payload=None):
    response = requests.post(
        f"{API_URL}{endpoint}",
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def api_patch(endpoint, payload):
    response = requests.patch(
        f"{API_URL}{endpoint}",
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def load_donations():
    try:
        result = api_get("/donations")
        return result.get("donations", []), None
    except requests.RequestException as error:
        return [], str(error)


def metric_card(label, value, note):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-note">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div style="padding:12px 5px 24px 5px;">
            <div style="font-size:27px;">🌱</div>
            <div style="font-family:'Space Grotesk';font-size:22px;
                        font-weight:800;color:#f0f7ff;">
                FoodRescue<span style="color:#32d6bd;"> AI</span>
            </div>
            <div style="font-size:11px;color:#91a3b9;
                        letter-spacing:1.5px;">
                INTELLIGENT FOOD REDISTRIBUTION
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("##### WORKSPACE")

    page = st.radio(
        "Navigation",
        [
            "Overview",
            "AI Prediction",
            "New Donation",
            "Donations",
            "NGO Network",
            "Model Insights",
        ],
        label_visibility="collapsed",
    )

    st.divider()

    try:
        api_get("/health")
        st.markdown("🟢 **Backend connected**")
    except requests.RequestException:
        st.markdown("🔴 **Backend offline**")
        st.caption("Start FastAPI to use live features.")

    st.caption("FoodRescue AI · Operations Console")
    st.caption("Portfolio project · ML + GenAI Engineering")


# --------------------------------------------------
# LOAD LIVE DATA
# --------------------------------------------------
donations, load_error = load_donations()
df = pd.DataFrame(donations)

if not df.empty:
    df["food_quantity_kg"] = pd.to_numeric(
        df["food_quantity_kg"], errors="coerce"
    )
    df["urgency_probability"] = pd.to_numeric(
        df["urgency_probability"], errors="coerce"
    )


# --------------------------------------------------
# PAGE 1: OVERVIEW
# --------------------------------------------------
if page == "Overview":

    st.markdown(
        """
        <div class="hero">
            <div class="eyebrow">AI OPERATIONS CENTER</div>
            <h1>Food redistribution, intelligently managed.</h1>
            <p>
                Monitor donations, predict urgency and coordinate
                food rescue operations from one place.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if load_error:
        st.error(f"Could not load live donation data: {load_error}")
        st.info("Make sure FastAPI is running at http://127.0.0.1:8000")
    else:
        total = len(df)
        urgent = (
            int(df["is_urgent"].fillna(False).astype(bool).sum())
            if not df.empty else 0
        )
        assigned = (
            int((df["status"] == "assigned").sum())
            if not df.empty else 0
        )
        food_kg = (
            float(df["food_quantity_kg"].sum())
            if not df.empty else 0
        )

        c1, c2, c3, c4 = st.columns(4)

        with c1:
            metric_card("TOTAL DONATIONS", total, "Live database records")
        with c2:
            metric_card("FOOD RESCUED", f"{food_kg:,.0f} kg", "Recorded donation quantity")
        with c3:
            metric_card("URGENT DONATIONS", urgent, "Flagged by ML model")
        with c4:
            metric_card("ASSIGNED", assigned, "Donations allocated to NGOs")

        st.write("")
        left, right = st.columns([1.5, 1])

        with left:
            st.markdown('<div class="section-label">OPERATIONS</div>',
                        unsafe_allow_html=True)
            st.subheader("Donation activity")

            if not df.empty:
                status_counts = (
                    df["status"].fillna("unknown")
                    .value_counts()
                    .rename_axis("Status")
                    .to_frame("Donations")
                )
                st.bar_chart(status_counts, height=280)
            else:
                st.info("No donations have been recorded yet.")

        with right:
            st.markdown('<div class="section-label">PRIORITY MONITOR</div>',
                        unsafe_allow_html=True)
            st.subheader("Urgency overview")

            if not df.empty:
                if "urgency_probability" in df.columns:
                    valid = df["urgency_probability"].dropna()
                    if not valid.empty:
                        st.metric(
                            "Average urgency probability",
                            f"{valid.mean():.1%}",
                        )
                    else:
                        st.info("No prediction data available yet.")
                st.metric("Pending / available",
                          int((df["status"] == "available").sum()))
                st.metric("Completed",
                          int((df["status"] == "completed").sum()))
            else:
                st.info("Waiting for donation data.")

        st.divider()
        st.markdown('<div class="section-label">LATEST RECORDS</div>',
                    unsafe_allow_html=True)
        st.subheader("Recent donations")

        if not df.empty:
            columns = [
                col for col in [
                    "id", "donor_name", "food_type",
                    "food_quantity_kg", "urgency_probability", "status"
                ] if col in df.columns
            ]
            st.dataframe(
                df[columns].head(8),
                use_container_width=True,
                hide_index=True,
            )


# --------------------------------------------------
# PAGE 2: AI PREDICTION
# --------------------------------------------------
elif page == "AI Prediction":

    st.markdown('<div class="section-label">MACHINE LEARNING</div>',
                unsafe_allow_html=True)
    st.title("AI urgency intelligence")
    st.caption("Evaluate food donations using the trained urgency prediction model.")

    with st.form("prediction_form"):
        st.subheader("Donation and delivery signals")

        col1, col2 = st.columns(2)

        with col1:
            time_to_expiry = st.number_input(
                "Time to expiry (hours)", 0.1, 1000.0, 10.0
            )
            food_quantity = st.number_input(
                "Food quantity (kg)", 0.1, 10000.0, 50.0
            )
            ngo_capacity = st.number_input(
                "NGO capacity available (kg)", 0.0, 10000.0, 100.0
            )
            perishability = st.selectbox(
                "Perishability score", [1, 2, 3], index=2
            )

        with col2:
            delivery_time = st.number_input(
                "Estimated delivery time (hours)", 0.1, 500.0, 2.0
            )
            distance = st.number_input(
                "Distance (km)", 0.0, 10000.0, 5.0
            )
            traffic = st.slider("Traffic score", 1.0, 10.0, 2.0)
            weather = st.slider("Weather risk", 0.0, 5.0, 1.0)

        efficiency = st.slider("NGO efficiency", 0.0, 1.0, 0.8)

        submitted = st.form_submit_button(
            "Run AI urgency analysis",
            use_container_width=True,
        )

    if submitted:
        payload = {
            "time_to_expiry": time_to_expiry,
            "food_quantity": food_quantity,
            "ngo_capacity_available": ngo_capacity,
            "perishability_score": perishability,
            "estimated_delivery_time": delivery_time,
            "distance_km": distance,
            "traffic_score": traffic,
            "weather_risk": weather,
            "ngo_efficiency": efficiency,
        }

        try:
            with st.spinner("Analyzing donation signals..."):
                result = api_post("/predict", payload)

            probability = result["urgency_probability"]
            prediction = result["is_urgent"]
            threshold = result["threshold"]

            st.divider()
            a, b, c = st.columns(3)

            a.metric("Urgency probability", f"{probability:.2%}")
            b.metric("Model decision",
                     "URGENT" if prediction else "NORMAL")
            c.metric("Decision threshold", f"{threshold:.3f}")

            st.subheader("Risk probability")
            st.progress(max(0.0, min(1.0, probability)))

            if prediction:
                st.error("High-priority donation: prioritize rapid coordination.")
            else:
                st.success("Normal-priority donation according to the model threshold.")

            st.caption(
                "The probability is the model output; the urgent decision "
                "depends on the configured threshold."
            )

        except requests.HTTPError as error:
            st.error(f"Prediction request failed: {error.response.text}")
        except requests.RequestException as error:
            st.error(f"Could not contact prediction API: {error}")


# --------------------------------------------------
# PAGE 3: CREATE DONATION
# --------------------------------------------------
elif page == "New Donation":

    st.markdown('<div class="section-label">DONATION INTAKE</div>',
                unsafe_allow_html=True)
    st.title("Register a food donation")
    st.caption("Create a database record and automatically calculate its urgency.")

    with st.form("new_donation_form"):
        donor = st.text_input("Donor / restaurant name")
        food_type = st.text_input("Food type", placeholder="Cooked rice")

        col1, col2 = st.columns(2)

        with col1:
            expiry = st.number_input("Time to expiry (hours)", 0.1, 1000.0, 10.0)
            quantity = st.number_input("Food quantity (kg)", 0.1, 10000.0, 50.0)
            capacity = st.number_input("NGO capacity available (kg)", 0.0, 10000.0, 100.0)
            perishability = st.selectbox("Perishability score", [1, 2, 3], index=2)

        with col2:
            delivery = st.number_input("Estimated delivery time (hours)", 0.1, 500.0, 2.0)
            distance = st.number_input("Distance (km)", 0.0, 10000.0, 5.0)
            traffic = st.slider("Traffic score", 1.0, 10.0, 2.0)
            weather = st.slider("Weather risk", 0.0, 5.0, 1.0)

        efficiency = st.slider("NGO efficiency", 0.0, 1.0, 0.8)

        save = st.form_submit_button(
            "Create donation + predict urgency",
            use_container_width=True,
        )

    if save:
        if not food_type.strip():
            st.warning("Please enter a food type.")
        else:
            payload = {
                "donor_name": donor.strip() or None,
                "food_type": food_type.strip(),
                "time_to_expiry": expiry,
                "food_quantity": quantity,
                "ngo_capacity_available": capacity,
                "perishability_score": perishability,
                "estimated_delivery_time": delivery,
                "distance_km": distance,
                "traffic_score": traffic,
                "weather_risk": weather,
                "ngo_efficiency": efficiency,
            }

            try:
                result = api_post("/donations", payload)
                donation = result.get("donation", {})

                st.success(result.get("message", "Donation created."))
                st.json(donation)

                if donation.get("is_urgent"):
                    st.warning("This donation was flagged as urgent.")
                else:
                    st.info("This donation was classified as normal priority.")

            except requests.HTTPError as error:
                st.error(f"Could not create donation: {error.response.text}")
            except requests.RequestException as error:
                st.error(f"API connection failed: {error}")


# --------------------------------------------------
# PAGE 4: DONATION MANAGEMENT
# --------------------------------------------------
elif page == "Donations":

    st.markdown('<div class="section-label">DATABASE MANAGEMENT</div>',
                unsafe_allow_html=True)
    st.title("Donation management")
    st.caption("Review donations, inspect details and assign available donations to NGOs.")

    if load_error:
        st.error(f"Could not load donations: {load_error}")
    elif df.empty:
        st.info("No donations found. Create your first donation.")
    else:
        filter_status = st.selectbox(
            "Filter by status",
            ["All", "available", "assigned", "completed", "cancelled"],
        )

        view = df.copy()
        if filter_status != "All":
            view = view[view["status"] == filter_status]

        display_cols = [
            c for c in [
                "id", "donor_name", "food_type",
                "food_quantity_kg", "urgency_probability", "is_urgent", "status"
            ] if c in view.columns
        ]

        st.dataframe(
            view[display_cols],
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        st.subheader("Donation actions")

        available_ids = (
            df.loc[df["status"] == "available", "id"].astype(int).tolist()
        )

        if available_ids:
            selected_id = st.selectbox(
                "Choose an available donation",
                available_ids,
            )

            if st.button("Automatically assign to best NGO"):
                try:
                    result = api_post(
                        f"/donations/{selected_id}/assign"
                    )
                    st.success(result.get("message", "Assignment successful."))
                    st.json(result)
                    st.rerun()

                except requests.HTTPError as error:
                    st.error(f"Assignment failed: {error.response.text}")
                except requests.RequestException as error:
                    st.error(f"Could not contact assignment API: {error}")
        else:
            st.info("There are no currently available donations to assign.")


# --------------------------------------------------
# PAGE 5: NGO NETWORK
# --------------------------------------------------
elif page == "NGO Network":

    st.markdown('<div class="section-label">REDISTRIBUTION NETWORK</div>',
                unsafe_allow_html=True)
    st.title("NGO network")
    st.caption("Explore the recommendation engine used for food redistribution.")

    try:
        from src.utils.ngo_recommendation import recommend_ngos

        quantity = st.number_input(
            "Donation quantity to evaluate (kg)",
            min_value=1.0,
            max_value=10000.0,
            value=50.0,
        )

        if st.button("Find suitable NGOs"):
            recommended = recommend_ngos(quantity)

            if recommended is None or recommended.empty:
                st.warning("No suitable NGOs were returned.")
            else:
                columns = [
                    c for c in [
                        "ngo_name", "capacity_available",
                        "distance_km", "Suitability (%)"
                    ] if c in recommended.columns
                ]

                st.dataframe(
                    recommended[columns],
                    use_container_width=True,
                    hide_index=True,
                )

                if not recommended.empty:
                    best = recommended.iloc[0]
                    st.success(
                        f"Top recommendation: {best['ngo_name']}"
                    )

    except Exception as error:
        st.warning(
            "The existing recommendation module could not be loaded. "
            "The live assignment API remains available from Donations."
        )
        st.caption(str(error))

    st.divider()
    st.info(
        "Live NGO capacity and assignment records are stored in PostgreSQL. "
        "The recommendation preview above uses the existing project "
        "recommendation module."
    )


# --------------------------------------------------
# PAGE 6: MODEL INSIGHTS
# --------------------------------------------------
elif page == "Model Insights":

    st.markdown('<div class="section-label">MODEL TRANSPARENCY</div>',
                unsafe_allow_html=True)
    st.title("Model insights")
    st.caption("Performance metrics and feature-level model explainability.")

    if METRICS_FILE.exists():
        try:
            with open(METRICS_FILE, "r", encoding="utf-8") as file:
                metrics = json.load(file)

            cols = st.columns(4)
            for col, key, label in zip(
                cols,
                ["precision", "recall", "f1", "roc_auc"],
                ["Precision", "Recall", "F1 score", "ROC AUC"],
            ):
                with col:
                    value = metrics.get(key)
                    col.metric(
                        label,
                        f"{value:.3f}" if isinstance(value, (int, float))
                        else "N/A",
                    )

            st.caption(
                "These are the saved evaluation metrics. If trained and "
                "evaluated on synthetic data, they must be described as "
                "synthetic-data results."
            )

        except (OSError, ValueError) as error:
            st.warning(f"Could not read model metrics: {error}")
    else:
        st.info("No saved model metrics file was found.")

    st.divider()
    st.subheader("Feature importance")

    if FEATURE_IMAGE.exists():
        st.image(
            str(FEATURE_IMAGE),
            caption="Feature importance from the trained model",
            use_container_width=True,
        )
    else:
        st.info("Feature importance image is not available.")

    st.divider()
    st.subheader("Live donation prediction records")

    if not df.empty and "urgency_probability" in df.columns:
        prediction_df = df[
            ["id", "food_type", "urgency_probability", "is_urgent"]
        ].dropna(subset=["urgency_probability"])

        if not prediction_df.empty:
            st.dataframe(
                prediction_df,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No saved predictions are available yet.")
    else:
        st.info("No donation predictions are available.")
