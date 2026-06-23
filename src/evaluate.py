import os
import pandas as pd
import matplotlib.pyplot as plt


def feature_importance_report(pipeline, X):
    """
    Generates explainability report for logistic regression model.
    Saves:
    - Feature importance CSV
    - Feature importance plot
    """

    # =====================================================
    # SAFE ARTIFACT FOLDER CREATION (CRITICAL FIX)
    # =====================================================
    os.makedirs("artifacts/reports", exist_ok=True)
    os.makedirs("artifacts/plots", exist_ok=True)

    # =====================================================
    # EXTRACT MODEL COMPONENTS
    # =====================================================
    model = pipeline.named_steps["model"]
    poly = pipeline.named_steps["poly"]

    # =====================================================
    # FEATURE NAMES + COEFFICIENTS
    # =====================================================
    feature_names = poly.get_feature_names_out(X.columns)
    coefficients = model.coef_[0]

    df = pd.DataFrame({
        "feature": feature_names,
        "importance": coefficients
    })

    df["abs_importance"] = df["importance"].abs()
    df = df.sort_values("abs_importance", ascending=False)

    # =====================================================
    # PRINT TOP FEATURES
    # =====================================================
    print("\nTOP 15 IMPORTANT FEATURES:")
    print(df.head(15))

    # =====================================================
    # SAVE FEATURE IMPORTANCE PLOT
    # =====================================================
    plt.figure(figsize=(10, 6))

    top_df = df.head(10)[::-1]

    plt.barh(top_df["feature"], top_df["importance"])
    plt.title("Top Feature Influence on Urgency Prediction")
    plt.xlabel("Coefficient Value")
    plt.tight_layout()

    plot_path = "artifacts/plots/feature_importance.png"
    plt.savefig(plot_path, dpi=300, bbox_inches="tight")
    plt.close()

    # =====================================================
    # SAVE CSV REPORT
    # =====================================================
    csv_path = "artifacts/reports/feature_importance.csv"
    df.to_csv(csv_path, index=False)

    print(f"\n✅ Feature importance saved to: {csv_path}")
    print(f"📊 Plot saved to: {plot_path}")

    return df