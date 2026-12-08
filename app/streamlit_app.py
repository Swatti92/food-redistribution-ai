from src.utils.ngo_recommendation import recommend_ngos
import sys
import os

sys.path.append(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..")
    )
)
import streamlit as st
import joblib
import pandas as pd
import json


from src.utils import pdf_report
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
# METRICS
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
# INPUT DF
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
# FEATURE ENGINEERING
# =========================
input_data = build_features(input_data)

# =========================
# =========================
# 🚀 PREDICTION ENGINE (FINAL UPGRADED VERSION)
# =========================
if st.button("🚀 Predict Urgency"):

    probability = model.predict_proba(input_data)[0][1]
    prediction = int(probability >= threshold)

    risk_score = probability * 100

    st.divider()
    st.metric("Urgency Probability", f"{probability:.2%}")


    # =========================
    # 📊 RISK GAUGE (VISUAL + CLEAN)
    # =========================
    st.subheader("📊 Risk Level")

    st.progress(int(risk_score))

    if risk_score < 40:
        st.success(f"🟢 LOW RISK — {risk_score:.1f}/100")
        risk_level = "LOW"
        risk_color = "🟢"
    elif risk_score < 70:
        st.warning(f"🟠 MEDIUM RISK — {risk_score:.1f}/100")
        risk_level = "MEDIUM"
        risk_color = "🟠"
    else:
        st.error(f"🔴 HIGH RISK — {risk_score:.1f}/100")
        risk_level = "HIGH"
        risk_color = "🔴"

    # =========================
    # 🎯 FINAL DECISION
    # =========================

    st.subheader("🎯 Final Decision")

    if prediction == 1:
        st.error("🚨 HIGH PRIORITY DONATION")
        decision = "HIGH PRIORITY"
    else:
        st.success("🍱 NORMAL PRIORITY DONATION")
        decision = "NORMAL PRIORITY"
    st.subheader("📋 Executive Dashboard")

    c1, c2, c3 = st.columns(3)

    c1.metric("Risk Score", f"{risk_score:.1f}/100")
    c2.metric("Decision", decision)
    c3.metric("Threshold", f"{threshold:.2f}")

    # =========================
    # 🧠 QUICK INSIGHT (1 LINE AI STYLE)
    # =========================
    st.info(
        f"{risk_color} Risk is {risk_level.lower()} and model classified this as {decision.lower()} case."
    )
    # =========================
    # 🧠 WHY THIS PREDICTION (FINAL CLEAN VERSION)
    # =========================

    st.divider()
    st.markdown("## 🧠 AI Decision Explanation Engine")
    st.caption("The model analyzes multiple risk signals and explains the prediction clearly.")

    # -------------------------
    # BUILD REASONS
    # -------------------------
    reasons = []

    if time_to_expiry < 10:
        reasons.append("🔴 Food expires very soon")

    if perishability_score == 3:
        reasons.append("🔴 Highly perishable food")

    if traffic_score > 7:
        reasons.append("🟠 Heavy traffic may delay delivery")

    if weather_risk > 3:
        reasons.append("🟠 Weather conditions increase risk")

    if estimated_delivery_time > (time_to_expiry * 0.5):
        reasons.append("🟠 Delivery time is high relative to expiry time")

    # fallback (model-based insight)
    if len(reasons) == 0:
        if probability > 0.5:
            reasons.append("🟡 Model detected moderate risk combination")
        else:
            reasons.append("🟢 No major urgency factors detected")

    # -------------------------
    # GROUPING
    # -------------------------
    high_risk = []
    medium_risk = []
    info = []

    for r in reasons:
        if "🔴" in r:
            high_risk.append(r)
        elif "🟠" in r:
            medium_risk.append(r)
        else:
            info.append(r)

    # -------------------------
    # DISPLAY CLEANLY
    # -------------------------
    if high_risk:
        st.markdown("### 🔴 Critical Risk Factors")
        for r in high_risk:
            st.markdown(f"- {r}")

    if medium_risk:
        st.markdown("### 🟠 Moderate Risk Factors")
        for r in medium_risk:
            st.markdown(f"- {r}")

    if info:
        st.markdown("### 🟡 Model Insights")
        for r in info:
            st.markdown(f"- {r}")

    # =========================
    # =========================
    # 🧠 AI GENERATED SUMMARY
    # =========================
    st.divider()
    st.header("🧠 AI Summary")

    summary = ""

    if risk_score >= 70:
        summary = "This donation has high urgency due to strong risk indicators."
    elif risk_score >= 40:
        summary = "This donation shows moderate urgency and should be monitored closely."
    else:
        summary = "This donation has low urgency and can follow normal processing."

    if time_to_expiry < 10:
        summary += " Food expiry time is a significant risk factor."

    if traffic_score > 7:
        summary += " Traffic conditions may delay delivery."

    if weather_risk > 3:
        summary += " Weather conditions increase delivery risk."

    st.info(summary)
    st.divider()
    st.header("🏥 Recommended NGOs")

    recommended = recommend_ngos(food_quantity)

    display = recommended[
        [
            "ngo_name",
            "capacity_available",
            "distance_km",
            "Suitability (%)"
        ]
    ].rename(
        columns={
            "ngo_name":"NGO",
            "capacity_available":"Capacity",
            "distance_km":"Distance (km)"
        }
    )

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True
    )

    best = recommended.iloc[0]

    st.success(
        f"""
    ### ✅ AI Recommendation

    **{best['ngo_name']}** is the best NGO for this donation.

    Reason:

    • Highest suitability score

    • Capacity available: {best['capacity_available']} kg

    • Distance: {best['distance_km']} km

    • Overall suitability: {best['Suitability (%)']}%
    """
    )

    # =========================
    # FEATURE IMPORTANCE
    # =========================
    st.divider()
    st.header("Model Explainability")

    img_path = "artifacts/plots/feature_importance.png"

    if os.path.exists(img_path):
        st.image(
            img_path,
            caption="Top Features Affecting Urgency"
        )
    # =========================
    # PDF REPORT (SAFE CALL)
    # =========================
    import time

    pdf_file = f"donation_report_{int(time.time())}.pdf"

    pdf_report.generate_pdf_report(
        pdf_file,
        probability,
        "HIGH PRIORITY" if prediction == 1 else "NORMAL PRIORITY",
        reasons,
        time_to_expiry,
        food_quantity,
        ngo_capacity_available,
        distance_km,
        traffic_score,
        weather_risk,
        ngo_efficiency,
        threshold
    )
    st.write("PDF EXISTS:", os.path.exists(pdf_file))
    st.write("PDF PATH:", os.path.abspath(pdf_file))

    with open(pdf_file, "rb") as f:
        st.download_button(
            label="📄 Download Donation Report",
            data=f,
            file_name=pdf_file,
            mime="application/pdf"
        )