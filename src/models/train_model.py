import os
import joblib
import mlflow
import mlflow.sklearn
import numpy as np

from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, PolynomialFeatures
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score
)


def train_model(df):

    X = df.drop(columns=["urgent"])
    y = df["urgent"]

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        stratify=y,
        random_state=42
    )

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("poly", PolynomialFeatures(degree=2, include_bias=False)),
        ("model", LogisticRegression(
            C=2.0,
            class_weight="balanced",
            solver="liblinear",
            max_iter=2000,
            random_state=42
        ))
    ])

    thresholds = np.arange(0.30, 0.80, 0.05)

    best_threshold = 0.50
    best_f1 = 0

    skf = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    mlflow.set_experiment("FoodRedistribution_Project")

    for threshold in thresholds:

        f1_scores = []

        for train_idx, val_idx in skf.split(X_train, y_train):

            X_tr = X_train.iloc[train_idx]
            X_val = X_train.iloc[val_idx]

            y_tr = y_train.iloc[train_idx]
            y_val = y_train.iloc[val_idx]

            pipeline.fit(X_tr, y_tr)

            probs = pipeline.predict_proba(X_val)[:, 1]
            preds = (probs >= threshold).astype(int)

            f1 = f1_score(y_val, preds)
            f1_scores.append(f1)

        avg_f1 = np.mean(f1_scores)

        print(f"Threshold {threshold:.2f} | F1: {avg_f1:.4f}")

        if avg_f1 > best_f1:
            best_f1 = avg_f1
            best_threshold = threshold

    pipeline.fit(X_train, y_train)

    probs_test = pipeline.predict_proba(X_test)[:, 1]
    preds_test = (probs_test >= best_threshold).astype(int)

    metrics = {
        "precision": precision_score(y_test, preds_test),
        "recall": recall_score(y_test, preds_test),
        "f1": f1_score(y_test, preds_test),
        "roc_auc": roc_auc_score(y_test, probs_test),
        "best_threshold": float(best_threshold)
    }

    os.makedirs("artifacts/models", exist_ok=True)

    joblib.dump(
        pipeline,
        "artifacts/models/model.pkl"
    )

    joblib.dump(
        best_threshold,
        "artifacts/models/threshold.pkl"
    )

    print("\n✅ MODEL SAVED")
    print(metrics)

    return (
        pipeline,
        metrics,
        best_threshold,
        X_test,
        y_test,
        probs_test
    )