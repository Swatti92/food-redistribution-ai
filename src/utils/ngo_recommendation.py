
from pathlib import Path

import pandas as pd


# Locate the project root independently of the terminal's working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
NGO_DATA_PATH = PROJECT_ROOT / "src" / "data" / "ngos.csv"

REQUIRED_COLUMNS = [
    "ngo_name",
    "capacity_available",
    "distance_km",
    "latitude",
    "longitude",
    "efficiency",
]


def recommend_ngos(food_quantity):
    """
    Rank NGOs that have enough available capacity for a donation.

    Scoring:
        Capacity:   45%
        Efficiency: 30%
        Distance:   25%
    """

    # 1. Validate donation quantity.
    if not isinstance(food_quantity, (int, float)):
        raise TypeError("Food quantity must be a number.")

    if food_quantity <= 0:
        raise ValueError("Food quantity must be greater than zero.")

    # 2. Load NGO data.
    if not NGO_DATA_PATH.exists():
        raise FileNotFoundError(
            f"NGO dataset not found: {NGO_DATA_PATH}"
        )

    ngos = pd.read_csv(NGO_DATA_PATH)

    # 3. Validate dataset structure.
    missing_columns = [
        col for col in REQUIRED_COLUMNS
        if col not in ngos.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required NGO columns: {missing_columns}"
        )

    if ngos.empty:
        return ngos.copy()

    # 4. Convert numeric columns safely.
    numeric_columns = [
        "capacity_available",
        "distance_km",
        "latitude",
        "longitude",
        "efficiency",
    ]

    for col in numeric_columns:
        ngos[col] = pd.to_numeric(
            ngos[col], errors="raise"
        )

    if ngos[numeric_columns].isna().any().any():
        raise ValueError("NGO dataset contains missing numeric values.")

    if (ngos["capacity_available"] < 0).any():
        raise ValueError("NGO capacity cannot be negative.")

    if (ngos["distance_km"] < 0).any():
        raise ValueError("NGO distance cannot be negative.")

    # Support efficiency stored either as 0-1 or 0-100.
    if ngos["efficiency"].max() > 1:
        if ngos["efficiency"].max() <= 100:
            ngos["efficiency"] = ngos["efficiency"] / 100
        else:
            raise ValueError(
                "Efficiency must use a 0-1 or 0-100 scale."
            )

    if not ngos["efficiency"].between(0, 1).all():
        raise ValueError("Efficiency values must be between 0 and 1.")

    # 5. Only recommend NGOs with enough capacity.
    ngos = ngos[
        ngos["capacity_available"] >= food_quantity
    ].copy()

    if ngos.empty:
        return ngos.assign(
            capacity_score=pd.Series(dtype=float),
            distance_score=pd.Series(dtype=float),
            suitability=pd.Series(dtype=float),
            **{"Suitability (%)": pd.Series(dtype=float)}
        )

    # 6. Calculate individual scores.
    ngos["capacity_score"] = (
        ngos["capacity_available"] / food_quantity
    ).clip(upper=1)

    # Closer NGOs receive higher scores.
    ngos["distance_score"] = 1 / (1 + ngos["distance_km"])

    # 7. Calculate weighted suitability.
    ngos["suitability"] = (
        0.45 * ngos["capacity_score"]
        + 0.30 * ngos["efficiency"]
        + 0.25 * ngos["distance_score"]
    )

    ngos["Suitability (%)"] = (
        ngos["suitability"] * 100
    ).round(1)

    # 8. Rank best NGO first.
    ngos = ngos.sort_values(
        "Suitability (%)",
        ascending=False
    ).reset_index(drop=True)

    return ngos
