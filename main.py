from src.evaluation.evaluate import create_reports
from src.data.generator import generate_data
from src.features.feature_engineering import build_features
from src.models.train_model import train_model


print("🚀 FOOD REDISTRIBUTION ML PIPELINE STARTED")

# =====================================================
# GENERATE DATA
# =====================================================

df = generate_data()

print("✅ Data Generated")

# =====================================================
# FEATURE ENGINEERING
# =====================================================

df = build_features(df)

print("✅ Features Created")

# =====================================================
# CREATE TARGET
# =====================================================

import numpy as np

expiry_risk = np.where(df["time_to_expiry"] < 8, 5.0,
               np.where(df["time_to_expiry"] < 16, 3.5,
               np.where(df["time_to_expiry"] < 30, 2.0, 0.5)))

delivery_risk = np.where(
    df["estimated_delivery_time"] > (df["time_to_expiry"] * 0.5),
    4.0,
    0.5
)

capacity_risk = np.where(
    df["food_quantity"] > df["ngo_capacity_available"],
    3.0,
    0.5
)

perishable_risk = df["perishability_score"] * 2.2
traffic_risk = df["traffic_score"] * 1.5
weather_effect = df["weather_risk"] * 1.7
distance_effect = df["distance_km"] / 25
ngo_risk = (1 - df["ngo_efficiency"]) * 4
extreme_risk = df["extreme_urgency"] * 5

risk_score = (
    expiry_risk +
    delivery_risk +
    capacity_risk +
    perishable_risk +
    traffic_risk +
    weather_effect +
    distance_effect +
    ngo_risk +
    extreme_risk
)

noise = np.random.normal(0, 2.0, len(df))
risk_score += noise

prob_urgent = 1 / (1 + np.exp(-(risk_score - 18)))

df["urgent"] = (prob_urgent > 0.5).astype(int)

print("✅ Target Created")

# =====================================================
# TRAIN MODEL
# =====================================================

pipeline, metrics, threshold, X_test, y_test, probs = train_model(df)
create_reports(
    pipeline,
    df.drop(columns=["urgent"]),
    metrics
)

print("\n🎯 FINAL RESULTS")
print(metrics)

print("\n✅ PIPELINE COMPLETED SUCCESSFULLY")