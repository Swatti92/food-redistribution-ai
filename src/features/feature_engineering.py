import numpy as np


def build_features(df):

    df = df.copy()

    df["expiry_delivery_gap"] = df["time_to_expiry"] - df["estimated_delivery_time"]
    df["capacity_stress"] = df["food_quantity"] / (df["ngo_capacity_available"] + 1e-6)

    df["high_perishability"] = (df["perishability_score"] == 3).astype(int)

    df["traffic_delivery_risk"] = df["traffic_score"] * df["estimated_delivery_time"]
    df["weather_distance_risk"] = df["weather_risk"] * df["distance_km"]

    df["ngo_overload"] = (df["capacity_stress"] > 1.0).astype(int)

    df["extreme_urgency"] = (
        (df["time_to_expiry"] < 10) &
        (df["perishability_score"] == 3)
    ).astype(int)

    return df