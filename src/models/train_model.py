
import os
import joblib
import mlflow
import numpy as np

from pathlib import Path

from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, PolynomialFeatures
from sklearn.linear_model import LogisticRegression

from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    accuracy_score,
    confusion_matrix
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "artifacts" / "models"


def train_model(df):

    # 1. Separate features and target.
    X = df.drop(columns=["urgent"])
    y = df["urgent"]

    if set(y.unique()) != {0, 1}:
        raise ValueError("Target column must contain both classes: 0 and 1.")

    if y.value_counts().min() < 6:
        raise ValueError("Not enough samples in each class for cross-validation.")

    # 2. Split training and testing data.
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        stratify=y,
        random_state=42
    )

    # 3. Build the ML pipeline.
    pipeline = Pipeline([
        ("poly", PolynomialFeatures(
            degree=2,
            include_bias=False
        )),
        ("scaler", StandardScaler()),
        ("model", LogisticRegression(
            C=2.0,
            class_weight="balanced",
            solver="liblinear",
            max_iter=2000,
            random_state=42
        ))
    ])

    # 4. Generate out-of-fold probabilities once.
    skf = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42
    )

    oof_probs = np.zeros(len(X_train))

    for train_idx, val_idx in skf.split(X_train, y_train):

        X_tr = X_train.iloc[train_idx]
        X_val = X_train.iloc[val_idx]

        y_tr = y_train.iloc[train_idx]

        pipeline.fit(X_tr, y_tr)

        oof_probs[val_idx] = pipeline.predict_proba(X_val)[:, 1]

    # 5. Find the best classification threshold.

    # Business-focused threshold selection:
    # Maximize recall while maintaining precision >= 90%.

    MIN_PRECISION = 0.90
    thresholds = np.round(np.arange(0.05, 0.951, 0.01), 2)

    best_threshold = None
    best_recall = -1.0
    best_precision = -1.0

    print("\nTHRESHOLD OPTIMIZATION")
    print("Minimum acceptable precision:", MIN_PRECISION)

    for threshold in thresholds:
        oof_preds = (oof_probs >= threshold).astype(int)

        current_precision = precision_score(
            y_train, oof_preds, zero_division=0
        )

        current_recall = recall_score(
            y_train, oof_preds, zero_division=0
        )

        print(
            f"Threshold: {threshold:.2f} | "
            f"Precision: {current_precision:.4f} | "
            f"Recall: {current_recall:.4f}"
        )

        # Select maximum recall among thresholds
        # that satisfy the minimum precision requirement.
        if current_precision >= MIN_PRECISION:
            if (
                current_recall > best_recall
                or (
                    current_recall == best_recall
                    and current_precision > best_precision
                )
            ):
                best_recall = current_recall
                best_precision = current_precision
                best_threshold = float(threshold)

    if best_threshold is None:
        raise ValueError(
            "No threshold satisfies the minimum precision "
            f"requirement of {MIN_PRECISION:.2f}. "
            "Consider reviewing the model or precision target."
        )

    print("\nSELECTED THRESHOLD")
    print("Threshold:", best_threshold)
    print("Cross-validation precision:", round(best_precision, 4))
    print("Cross-validation recall:", round(best_recall, 4))


    # 6. Train final model using the complete training set.
    pipeline.fit(X_train, y_train)

    # 7. Evaluate using untouched test data.
    probs_test = pipeline.predict_proba(X_test)[:, 1]

    preds_test = (
        probs_test >= best_threshold
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_test,
        preds_test,
        labels=[0, 1]
    ).ravel()

    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0

    metrics = {
        "precision": float(precision_score(
            y_test, preds_test, zero_division=0
        )),
        "recall": float(recall_score(
            y_test, preds_test, zero_division=0
        )),
        "f1": float(f1_score(
            y_test, preds_test, zero_division=0
        )),
        "roc_auc": float(roc_auc_score(
            y_test, probs_test
        )),
        "average_precision": float(average_precision_score(
            y_test, probs_test
        )),
        "accuracy": float(accuracy_score(
            y_test, preds_test
        )),
        "specificity": float(specificity),
        "best_threshold": float(best_threshold)
    }

    # 8. Save trained model and threshold.
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    model_path = MODEL_DIR / "model.pkl"
    threshold_path = MODEL_DIR / "threshold.pkl"

    joblib.dump(pipeline, model_path)
    joblib.dump(best_threshold, threshold_path)

    # 9. Record experiment details in MLflow.

    # 9. Record experiment details in MLflow.
    try:
        mlflow.set_experiment("FoodRedistribution_Project")

        with mlflow.start_run(
            run_name="Logistic_Regression_Polynomial"
        ):

            mlflow.log_params({
                "model": "LogisticRegression",
                "polynomial_degree": 2,
                "scaler": "StandardScaler",
                "C": 2.0,
                "class_weight": "balanced",
                "solver": "liblinear",
                "max_iter": 2000,
                "cv_folds": 5,
                "test_size": 0.20
            })

            mlflow.log_metrics(metrics)
            mlflow.log_artifact(str(model_path))
            mlflow.log_artifact(str(threshold_path))

        print("MLflow tracking completed successfully.")

    except Exception as error:
        print("WARNING: MLflow tracking unavailable.")
        print("Reason:", error)
        print("Model training and saving are unaffected.")

    print("\nMODEL TRAINING COMPLETED")
    print("Best threshold:", best_threshold)
    print("\nFINAL TEST METRICS")
    print(metrics)
    print("\nMODEL SAVED:", model_path)

    return (
        pipeline,
        metrics,
        best_threshold,
        X_test,
        y_test,
        probs_test
    )
