"""Feature engineering, label generation and the trained model (needs `python main.py` first)."""
import joblib
import pandas as pd
import pytest

from src.data.generator import generate_data
from src.features.feature_engineering import build_features
from src.features.target import create_target
from tests.conftest import ROOT

URGENT = dict(time_to_expiry=2, food_quantity=50, ngo_capacity_available=100, perishability_score=3,
              estimated_delivery_time=3, distance_km=40, traffic_score=8, weather_risk=4, ngo_efficiency=0.5)
RELAXED = dict(time_to_expiry=70, food_quantity=20, ngo_capacity_available=500, perishability_score=1,
               estimated_delivery_time=1, distance_km=3, traffic_score=1, weather_risk=0, ngo_efficiency=0.95)


def test_generated_data_is_reproducible_and_in_range():
    a, b = generate_data(200, seed=1), generate_data(200, seed=1)
    pd.testing.assert_frame_equal(a, b)
    assert a["perishability_score"].isin([1, 2, 3]).all() and a["ngo_efficiency"].between(0.4, 1).all()


def test_engineered_features():
    f = build_features(pd.DataFrame([URGENT]))
    assert f.loc[0, "expiry_delivery_gap"] == -1
    assert f.loc[0, "capacity_stress"] == pytest.approx(0.5, rel=1e-3)
    assert f.loc[0, "high_perishability"] == 1 and f.loc[0, "extreme_urgency"] == 1
    assert build_features(pd.DataFrame([RELAXED])).loc[0, "extreme_urgency"] == 0


def test_target_has_both_classes():
    labelled = create_target(build_features(generate_data(1000, seed=3)))
    assert set(labelled["urgent"].unique()) == {0, 1}


def test_model_gives_higher_urgency_to_the_urgent_case():
    model = joblib.load(ROOT / "artifacts" / "models" / "model.pkl")
    p_urgent = model.predict_proba(build_features(pd.DataFrame([URGENT])))[0, 1]
    p_relaxed = model.predict_proba(build_features(pd.DataFrame([RELAXED])))[0, 1]
    assert 0 <= p_relaxed < p_urgent <= 1


def test_predict_endpoint_and_validation(client):
    ok = client.post("/predict", json=URGENT)
    assert ok.status_code == 200 and ok.json()["is_urgent"] == 1
    assert client.post("/predict", json={**URGENT, "food_quantity": -5}).status_code == 422
    assert client.post("/predict", json={**URGENT, "surprise": 1}).status_code == 422
