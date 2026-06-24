import streamlit as st
import joblib
import pandas as pd
import json
import os
import sys
import os

sys.path.append(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..")
    )
)
from src.features.feature_engineering import build_features

# =========================
# CONFIG
# =========================
st.set_page_config(
    page_title="Food Redistribution AI",
    page_icon="🍱",
    layout="wide"
)

# =========================
# LOAD MODEL
# =========================
model = joblib.load("artifacts/models/model.pkl")
threshold = joblib.load("artifacts/models/threshold.pkl")

# =========================
# HEADER
# =========================
st.title("🍱 Food Redistribution AI")
st.subheader("AI-powered Food Donation Prioritization System")

# =========================
# METRICS (OPTIONAL)
# =========================
if os.path.exists("artifacts/reports/final_metrics.json"):
    with open("artifacts/reports/final_metrics.json", "r") as f:
        metrics = json.load(f)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Precision", f"{metrics['precision']:.3f}")
    c2.metric("Recall", f"{metrics['recall']:.3f}")
    c3.metric("F1 Score", f"{metrics['f1']:.3f}")
    c4.metric("ROC AUC", f"{metrics['roc_auc']:.3f}")

st.divider()

# =========================
# INPUTS
# =========================
st.header("Prediction Inputs")

col1, col2 = st.columns(2)

with col1:
    time_to_expiry = st.slider("Time To Expiry (hours)", 1.0, 72.0, 12.0)
    food_quantity = st.slider("Food Quantity", 20.0, 500.0, 150.0)
    ngo_capacity_available = st.slider("NGO Capacity Available", 50.0, 600.0, 250.0)
    perishability_score = st.selectbox("Perishability Score", [1, 2, 3])

with col2:
    estimated_delivery_time = st.slider("Estimated Delivery Time", 0.5, 12.0, 3.0)
    distance_km = st.slider("Distance (KM)", 1.0, 80.0, 15.0)
    traffic_score = st.slider("Traffic Score", 1.0, 10.0, 5.0)
    weather_risk = st.slider("Weather Risk", 0.0, 5.0, 2.0)

ngo_efficiency = st.slider("NGO Efficiency", 0.4, 1.0, 0.8)

# =========================
# CREATE INPUT DF
# =========================
input_data = pd.DataFrame([{
    "time_to_expiry": time_to_expiry,
    "food_quantity": food_quantity,
    "ngo_capacity_available": ngo_capacity_available,
    "perishability_score": perishability_score,
    "estimated_delivery_time": estimated_delivery_time,
    "distance_km": distance_km,
    "traffic_score": traffic_score,
    "weather_risk": weather_risk,
    "ngo_efficiency": ngo_efficiency
}])

# =========================
# FEATURE ENGINEERING (CRITICAL FIX)
# =========================
input_data = build_features(input_data)

# =========================
# =========================
# PREDICTION
# =========================

if st.button("🚀 Predict Urgency"):

    probability = model.predict_proba(input_data)[0][1]
    prediction = int(probability >= threshold)

    st.divider()

    st.metric("Urgency Probability", f"{probability:.2%}")

    if prediction == 1:
        st.error("🚨 HIGH PRIORITY DONATION")
    else:
        st.success("🍱 NORMAL PRIORITY DONATION")

    # =========================
    # WHY THIS PREDICTION?
    # =========================
    ngo_overload = input_data["ngo_overload"].iloc[0]
    extreme_urgency = input_data["extreme_urgency"].iloc[0]
    capacity_stress = input_data["capacity_stress"].iloc[0]

    st.subheader("🔍 Why this prediction?")

    reasons = []

    if time_to_expiry < 10:
        reasons.append("🔴 Food expires very soon")

    if perishability_score == 3:
        reasons.append("🔴 Highly perishable food")

    if ngo_overload == 1:
        reasons.append("🔴 NGO capacity is overloaded")

    if traffic_score > 7:
        reasons.append("🟠 Heavy traffic may delay delivery")

    if weather_risk > 3:
        reasons.append("🟠 Weather conditions increase risk")
    if estimated_delivery_time > (time_to_expiry * 0.5):
        reasons.append(
            "🟠 Delivery time is high relative to expiry time"
    )

    if len(reasons) == 0:

        if probability > 0.50:
            reasons.append(
            "🟡 Model detected a combination of moderate risk factors"
        )
        else:
            reasons.append(
            "🟢 No major urgency factors detected"
        )

for reason in reasons:
    st.write(reason)

# =========================
# FEATURE IMPORTANCE
# =========================
st.divider()
st.header("Model Explainability")

if os.path.exists("artifacts/plots/feature_importance.png"):
    st.image(
        "artifacts/plots/feature_importance.png",
        caption="Top Features Affecting Urgency"
    )