import os
import json
import pandas as pd
import matplotlib.pyplot as plt


def create_reports(pipeline, X, metrics):
    """
    Creates evaluation reports and plots.
    """

    os.makedirs("artifacts/reports", exist_ok=True)
    os.makedirs("artifacts/plots", exist_ok=True)

    # =====================================================
    # FEATURE IMPORTANCE
    # =====================================================

    model = pipeline.named_steps["model"]
    poly = pipeline.named_steps["poly"]

    feature_names = poly.get_feature_names_out(X.columns)
    coefficients = model.coef_[0]

    importance_df = pd.DataFrame({
        "feature": feature_names,
        "importance": coefficients
    })

    importance_df["abs_importance"] = (
        importance_df["importance"].abs()
    )

    importance_df = importance_df.sort_values(
        "abs_importance",
        ascending=False
    )

    # Save CSV
    importance_df.to_csv(
        "artifacts/reports/feature_importance.csv",
        index=False
    )

    # =====================================================
    # FEATURE IMPORTANCE PLOT
    # =====================================================

    top10 = importance_df.head(10)

    plt.figure(figsize=(10, 6))
    plt.barh(
        top10["feature"][::-1],
        top10["importance"][::-1]
    )

    plt.title("Top 10 Important Features")
    plt.tight_layout()

    plt.savefig(
        "artifacts/plots/feature_importance.png"
    )

    plt.close()

    # =====================================================
    # METRICS REPORT
    # =====================================================

    with open(
        "artifacts/reports/final_metrics.json",
        "w"
    ) as f:
        json.dump(metrics, f, indent=4)

    print(
        "\n✅ Feature Importance Saved"
    )

    print(
        "✅ Metrics Report Saved"
    )

    return importance_df