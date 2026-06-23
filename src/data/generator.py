import numpy as np
import pandas as pd


def generate_data(n_samples=5000, seed=42):
    np.random.seed(seed)

    time_to_expiry = np.random.uniform(1, 72, n_samples)
    food_quantity = np.random.uniform(20, 500, n_samples)
    ngo_capacity_available = np.random.uniform(50, 600, n_samples)

    perishability_score = np.random.choice([1, 2, 3], size=n_samples, p=[0.3, 0.4, 0.3])

    estimated_delivery_time = np.random.uniform(0.5, 12, n_samples)
    distance_km = np.random.uniform(1, 80, n_samples)
    traffic_score = np.random.uniform(1, 10, n_samples)
    weather_risk = np.random.uniform(0, 5, n_samples)
    ngo_efficiency = np.random.uniform(0.4, 1.0, n_samples)

    df = pd.DataFrame({
        "time_to_expiry": time_to_expiry,
        "food_quantity": food_quantity,
        "ngo_capacity_available": ngo_capacity_available,
        "perishability_score": perishability_score,
        "estimated_delivery_time": estimated_delivery_time,
        "distance_km": distance_km,
        "traffic_score": traffic_score,
        "weather_risk": weather_risk,
        "ngo_efficiency": ngo_efficiency
    })

    return df