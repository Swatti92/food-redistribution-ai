from fastapi import FastAPI
import joblib
import pandas as pd

# 🔥 IMPORTANT: same preprocessing as training
from src.features.feature_engineering import build_features

app = FastAPI(title="Food Redistribution AI API")

# Load model + threshold ONCE (faster + production style)
model = joblib.load("artifacts/models/model.pkl")
threshold = joblib.load("artifacts/models/threshold.pkl")


@app.get("/")
def home():
    return {"message": "Food Redistribution AI is running 🚀"}


@app.post("/predict")
def predict(data: dict):
    """
    Input format:
    {
        "time_to_expiry": 10,
        "food_quantity": 50,
        "ngo_capacity_available": 100,
        "perishability_score": 3,
        "estimated_delivery_time": 2,
        "distance_km": 5,
        "traffic_score": 2,
        "weather_risk": 1,
        "ngo_efficiency": 0.8
    }
    """

    # 1. Convert input → DataFrame
    df = pd.DataFrame([data])

    # 2. 🔥 Feature engineering (VERY IMPORTANT FIX)
    df = build_features(df)

    # 3. Predict probability
    prob = model.predict_proba(df)[:, 1][0]

    # 4. Apply threshold
    prediction = int(prob >= threshold)

    return {
        "urgency_probability": float(prob),
        "is_urgent": prediction,
        "threshold": float(threshold)
    }