"""Is the trained model better than simple baselines? (on the same held-out split)

Run from the project root, after `python main.py`:
    python -m src.evaluation.baseline_comparison

Why this exists: the urgency label is generated from a formula over the same inputs
(see src/features/target.py), so high scores mostly show that the model can re-learn
that formula. Comparing against simple rules makes that visible and keeps the claims honest.
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.data.generator import generate_data
from src.features.feature_engineering import build_features
from src.features.target import create_target

ROOT = Path(__file__).resolve().parents[2]


def _row(name, y_true, y_pred, score=None):
    return {
        "Model": name,
        "Precision": precision_score(y_true, y_pred, zero_division=0),
        "Recall": recall_score(y_true, y_pred, zero_division=0),
        "F1": f1_score(y_true, y_pred, zero_division=0),
        "ROC-AUC": roc_auc_score(y_true, score) if score is not None else np.nan,
    }


def main() -> None:
    df = create_target(build_features(generate_data()))
    X, y = df.drop(columns=["urgent"]), df["urgent"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=42)

    rows = [_row("Always 'urgent' (no model)", y_test, np.ones(len(y_test), dtype=int))]

    # Rule 1: only look at how soon the food expires.
    rows.append(_row("Rule: expires within 16 h", y_test, (X_test["time_to_expiry"] < 16).astype(int),
                     score=-X_test["time_to_expiry"]))

    # Rule 2: expiry plus perishability, the way a coordinator might triage by hand.
    rule2 = ((X_test["time_to_expiry"] < 16) | (X_test["perishability_score"] == 3)).astype(int)
    rows.append(_row("Rule: expires < 16 h OR highly perishable", y_test, rule2,
                     score=X_test["perishability_score"] * 10 - X_test["time_to_expiry"]))

    # Plain logistic regression, no polynomial features.
    plain = Pipeline([("scaler", StandardScaler()), ("model", LogisticRegression(max_iter=2000, class_weight="balanced"))])
    plain.fit(X_train, y_train)
    p = plain.predict_proba(X_test)[:, 1]
    rows.append(_row("Plain logistic regression", y_test, (p >= 0.5).astype(int), score=p))

    # The project's trained model (polynomial features + tuned threshold).
    model_path, thr_path = ROOT / "artifacts" / "models" / "model.pkl", ROOT / "artifacts" / "models" / "threshold.pkl"
    if model_path.exists() and thr_path.exists():
        model, threshold = joblib.load(model_path), float(joblib.load(thr_path))
        p = model.predict_proba(X_test)[:, 1]
        rows.append(_row(f"Project model (poly + threshold {threshold:.2f})", y_test, (p >= threshold).astype(int), score=p))
    else:
        print("Trained model not found: run `python main.py` first to include it.\n")

    table = pd.DataFrame(rows).set_index("Model")
    print(table.to_string(float_format=lambda v: f"{v:.3f}"))
    print(f"\nTest rows: {len(y_test)}  |  share urgent: {y_test.mean():.1%}")
    print("Reading this honestly: labels come from a formula over these same inputs plus noise, so a good score "
          "means the model recovered that formula, not that it predicts real-world urgency.")


if __name__ == "__main__":
    main()
