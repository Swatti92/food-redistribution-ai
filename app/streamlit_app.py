import streamlit as st
import joblib
import pandas as pd
import json
import os

st.set_page_config(
    page_title="Food Redistribution AI",
    page_icon="🍱",
    layout="wide"
)

# =====================================================
# LOAD MODEL
# =====================================================

model = joblib.load("artifacts/models/model.pkl")
threshold = joblib.load("artifacts/models/threshold.pkl")

# =====================================================
# HEADER
# =====================================================

st.title("🍱 Food Redistribution AI")
st.subheader("AI-powered Food Donation Prioritization System")

# =====================================================
# METRICS SECTION
# =====================================================

if os.path.exists("artifacts/reports/final_metrics.json"):

    with open("artifacts/reports/final_metrics.json", "r") as f:
        metrics = json.load(f)

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Precision", f"{metrics['precision']:.3f}")
    col2.metric("Recall", f"{metrics['recall']:.3f}")
    col3.metric("F1 Score", f"{metrics['f1']:.3f}")
    col4.metric("ROC AUC", f"{metrics['roc_auc']:.3f}")

st.divider()

# =====================================================
# INPUT SECTION
# =====================================================

st.header("Prediction Inputs")

col1, col2 = st.columns(2)

with col1:

    time_to_expiry = st.slider(
        "Time To Expiry (hours)",
        1.0, 72.0, 12.0
    )

    food_quantity = st.slider(
        "Food Quantity",
        20.0, 500.0, 150.0
    )

    ngo_capacity_available = st.slider(
        "NGO Capacity Available",
        50.0, 600.0, 250.0
    )

    perishability_score = st.selectbox(
        "Perishability Score",
        [1, 2, 3]
    )

with col2:

    estimated_delivery_time = st.slider(
        "Estimated Delivery Time",
        0.5, 12.0, 3.0
    )

    distance_km = st.slider(
        "Distance (KM)",
        1.0, 80.0, 15.0
    )

    traffic_score = st.slider(
        "Traffic Score",
        1.0, 10.0, 5.0
    )

    weather_risk = st.slider(
        "Weather Risk",
        0.0, 5.0, 2.0
    )

ngo_efficiency = st.slider(
    "NGO Efficiency",
    0.4, 1.0, 0.8
)

# =====================================================
# FEATURE ENGINEERING
# =====================================================

expiry_delivery_gap = time_to_expiry - estimated_delivery_time

capacity_stress = food_quantity / (ngo_capacity_available + 1e-6)

high_perishability = int(perishability_score == 3)

traffic_delivery_risk = traffic_score * estimated_delivery_time

weather_distance_risk = weather_risk * distance_km

ngo_overload = int(capacity_stress > 1.0)

extreme_urgency = int(
    time_to_expiry < 10 and perishability_score == 3
)

# =====================================================
# PREDICT
# =====================================================

if st.button("🚀 Predict Urgency"):

    data = pd.DataFrame([{
        "time_to_expiry": time_to_expiry,
        "food_quantity": food_quantity,
        "ngo_capacity_available": ngo_capacity_available,
        "perishability_score": perishability_score,
        "estimated_delivery_time": estimated_delivery_time,
        "distance_km": distance_km,
        "traffic_score": traffic_score,
        "weather_risk": weather_risk,
        "ngo_efficiency": ngo_efficiency,
        "expiry_delivery_gap": expiry_delivery_gap,
        "capacity_stress": capacity_stress,
        "high_perishability": high_perishability,
        "traffic_delivery_risk": traffic_delivery_risk,
        "weather_distance_risk": weather_distance_risk,
        "ngo_overload": ngo_overload,
        "extreme_urgency": extreme_urgency
    }])

    probability = model.predict_proba(data)[0][1]

    prediction = int(probability >= threshold)

    st.divider()

    if prediction == 1:

        st.error(
            f"🚨 HIGH PRIORITY DONATION\n\nUrgency Probability: {probability:.2%}"
        )

    else:

        st.success(
            f"✅ NORMAL PRIORITY DONATION\n\nUrgency Probability: {probability:.2%}"
        )

# =====================================================
# FEATURE IMPORTANCE
# =====================================================

st.divider()

st.header("Model Explainability")

if os.path.exists("artifacts/plots/feature_importance.png"):
    st.image(
        "artifacts/plots/feature_importance.png",
        caption="Top Features Affecting Urgency"
    )