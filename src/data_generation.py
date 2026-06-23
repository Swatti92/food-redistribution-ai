# =========================================================
# DATA GENERATION MODULE
# =========================================================

import numpy as np
import pandas as pd

SEED = 42
np.random.seed(SEED)


def generate_data(n_samples=5000):
    """
    Generates synthetic food redistribution dataset.
    This simulates real-world NGO + logistics + food urgency system.
    """

    # =====================================================
    # BASE FEATURES
    # =====================================================
    time_to_expiry = np.random.uniform(1, 72, n_samples)
    food_quantity = np.random.uniform(20, 500, n_samples)
    ngo_capacity_available = np.random.uniform(50, 600, n_samples)

    perishability_score = np.random.choice([1, 2, 3], size=n_samples, p=[0.3, 0.4, 0.3])

    estimated_delivery_time = np.random.uniform(0.5, 12, n_samples)
    distance_km = np.random.uniform(1, 80, n_samples)
    traffic_score = np.random.uniform(1, 10, n_samples)
    weather_risk = np.random.uniform(0, 5, n_samples)
    ngo_efficiency = np.random.uniform(0.4, 1.0, n_samples)

    # =====================================================
    # FEATURE ENGINEERING
    # =====================================================
    expiry_delivery_gap = time_to_expiry - estimated_delivery_time
    capacity_stress = food_quantity / (ngo_capacity_available + 1e-6)

    high_perishability = (perishability_score == 3).astype(int)

    traffic_delivery_risk = traffic_score * estimated_delivery_time
    weather_distance_risk = weather_risk * distance_km

    ngo_overload = (capacity_stress > 1.0).astype(int)

    extreme_urgency = ((time_to_expiry < 10) & (perishability_score == 3)).astype(int)

    # =====================================================
    # RISK MODEL (GROUND TRUTH GENERATION)
    # =====================================================
    expiry_risk = np.where(time_to_expiry < 8, 5.0,
                  np.where(time_to_expiry < 16, 3.5,
                  np.where(time_to_expiry < 30, 2.0, 0.5)))

    delivery_risk = np.where(estimated_delivery_time > (time_to_expiry * 0.5), 4.0, 0.5)
    capacity_risk = np.where(food_quantity > ngo_capacity_available, 3.0, 0.5)

    perishable_risk = perishability_score * 2.2
    traffic_risk = traffic_score * 1.5
    weather_effect = weather_risk * 1.7
    distance_effect = distance_km / 25
    ngo_risk = (1 - ngo_efficiency) * 4
    extreme_risk = extreme_urgency * 5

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

    # noise for realism
    noise = np.random.normal(0, 2.0, n_samples)
    risk_score += noise

    # probability conversion
    risk_score = np.clip(risk_score, -50, 50)
    prob_urgent = 1 / (1 + np.exp(-(risk_score - 18)))

    urgent = (prob_urgent > 0.5).astype(int)

    # =====================================================
    # FINAL DATAFRAME
    # =====================================================
    df = pd.DataFrame({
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
        "extreme_urgency": extreme_urgency,

        "urgent": urgent
    })

    return df