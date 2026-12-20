
import logging
from pathlib import Path
from typing import Optional

import joblib
import pandas as pd
import psycopg
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.db import get_connection
from fastapi import Depends
from app.auth import require_role

# Legacy endpoints are for administrators only.
ADMIN_ONLY = [Depends(require_role("admin"))]
from src.features.feature_engineering import build_features
from typing import Literal

# --------------------------------------------------
# Configuration and model loading
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

model = joblib.load(BASE_DIR / "artifacts" / "models" / "model.pkl")
threshold = joblib.load(BASE_DIR / "artifacts" / "models" / "threshold.pkl")

app = FastAPI(title="Food Redistribution AI API")


# --------------------------------------------------
# Request validation
# --------------------------------------------------

class DonationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_to_expiry: float = Field(gt=0)
    food_quantity: float = Field(gt=0)
    ngo_capacity_available: float = Field(ge=0)
    perishability_score: int = Field(ge=1, le=3)
    estimated_delivery_time: float = Field(gt=0)
    distance_km: float = Field(ge=0)
    traffic_score: float = Field(ge=1, le=10)
    weather_risk: float = Field(ge=0, le=5)
    ngo_efficiency: float = Field(ge=0, le=1)


class DonationCreate(DonationInput):
    donor_name: Optional[str] = Field(default=None, max_length=150)
    food_type: str = Field(min_length=1, max_length=100)


# --------------------------------------------------
# Prediction helper
# --------------------------------------------------

def predict_urgency(data: DonationInput):
    df = pd.DataFrame([data.model_dump()])
    df = build_features(df)

    probability = float(model.predict_proba(df)[:, 1][0])
    prediction = int(probability >= threshold)

    return probability, prediction


# --------------------------------------------------
# Basic endpoints
# --------------------------------------------------

@app.get("/")
def home():
    return {"message": "Food Redistribution AI API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


# --------------------------------------------------
# ML prediction endpoint
# --------------------------------------------------

@app.post("/predict")
def predict(data: DonationInput):
    probability, prediction = predict_urgency(data)

    return {
        "urgency_probability": probability,
        "is_urgent": prediction,
        "threshold": float(threshold),
    }


# --------------------------------------------------
# Create donation and save prediction to PostgreSQL
# --------------------------------------------------

@app.post("/donations", status_code=status.HTTP_201_CREATED, dependencies=ADMIN_ONLY)
def create_donation(data: DonationCreate):
    try:
        # Keep only the nine fields expected by the ML model.
        prediction_input = DonationInput(
            **data.model_dump(include=set(DonationInput.model_fields))
        )

        probability, prediction = predict_urgency(prediction_input)

        # Insert the donation and its ML prediction.
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO donations (
                        donor_name,
                        food_type,
                        time_to_expiry_hours,
                        food_quantity_kg,
                        ngo_capacity_available_kg,
                        perishability_score,
                        estimated_delivery_time_hours,
                        distance_km,
                        traffic_score,
                        weather_risk,
                        ngo_efficiency,
                        urgency_probability,
                        is_urgent
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s
                    )
                    RETURNING id, status, created_at
                    """,
                    (
                        data.donor_name,
                        data.food_type,
                        data.time_to_expiry,
                        data.food_quantity,
                        data.ngo_capacity_available,
                        data.perishability_score,
                        data.estimated_delivery_time,
                        data.distance_km,
                        data.traffic_score,
                        data.weather_risk,
                        data.ngo_efficiency,
                        probability,
                        bool(prediction),
                    ),
                )

                saved_donation = cur.fetchone()

        return {
            "message": "Donation created successfully",
            "donation": {
                "id": saved_donation["id"],
                "donor_name": data.donor_name,
                "food_type": data.food_type,
                "status": saved_donation["status"],
                "urgency_probability": probability,
                "is_urgent": prediction,
                "created_at": saved_donation["created_at"],
            },
        }

    except psycopg.Error:
        logger.exception("Database error while creating donation")
        raise HTTPException(
            status_code=503,
            detail="Database operation failed. Please try again later.",
        )

    except Exception:
        logger.exception("Unexpected error while creating donation")
        raise HTTPException(
            status_code=500,
            detail="Unable to create donation due to an internal error.",
        )
@app.get("/donations", dependencies=ADMIN_ONLY)
def get_donations():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM donations
                    ORDER BY created_at DESC
                    """
                )
                donations = cur.fetchall()

        return {
            "count": len(donations),
            "donations": donations,
        }

    except psycopg.Error:
        logger.exception("Database error while fetching donations")
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve donations right now.",
        )
@app.get("/donations/{donation_id}", dependencies=ADMIN_ONLY)
def get_donation(donation_id: int):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM donations
                    WHERE id = %s
                    """,
                    (donation_id,),
                )
                donation = cur.fetchone()

        if donation is None:
            raise HTTPException(
                status_code=404,
                detail="Donation not found",
            )

        return {"donation": donation}

    except psycopg.Error:
        logger.exception("Database error while fetching donation")
        raise HTTPException(
            status_code=503,
            detail="Unable to retrieve donation right now.",
        )
class DonationStatusUpdate(BaseModel):
    status: Literal["available", "assigned", "completed", "cancelled"]


@app.patch("/donations/{donation_id}/status", dependencies=ADMIN_ONLY)
def update_donation_status(
    donation_id: int,
    data: DonationStatusUpdate,
):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE donations
                    SET status = %s
                    WHERE id = %s
                    RETURNING id, donor_name, food_type, status
                    """,
                    (data.status, donation_id),
                )
                donation = cur.fetchone()

        if donation is None:
            raise HTTPException(
                status_code=404,
                detail="Donation not found",
            )

        return {
            "message": "Donation status updated successfully",
            "donation": donation,
        }

    except psycopg.Error:
        logger.exception("Database error while updating donation")
        raise HTTPException(
            status_code=503,
            detail="Unable to update donation right now.",
        )
@app.post("/donations/{donation_id}/assign", dependencies=ADMIN_ONLY)
def assign_donation(donation_id: int):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                # Lock the donation to prevent simultaneous assignments.
                cur.execute(
                    """
                    SELECT id, food_quantity_kg, status
                    FROM donations
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (donation_id,),
                )
                donation = cur.fetchone()

                if donation is None:
                    raise HTTPException(404, "Donation not found")

                if donation["status"] != "available":
                    raise HTTPException(
                        409, "Only available donations can be assigned"
                    )

                # Find the most efficient active NGO with enough capacity.
                cur.execute(
                    """
                    SELECT id, name, capacity_available_kg, efficiency
                    FROM ngos
                    WHERE is_active = TRUE
                      AND capacity_available_kg >= %s
                    ORDER BY efficiency DESC, id ASC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    (donation["food_quantity_kg"],),
                )
                ngo = cur.fetchone()

                if ngo is None:
                    raise HTTPException(
                        409, "No active NGO has sufficient capacity"
                    )

                # Save the assignment.
                cur.execute(
                    """
                    INSERT INTO donation_assignments
                        (donation_id, ngo_id, assignment_status)
                    VALUES (%s, %s, 'pending')
                    RETURNING id, assigned_at
                    """,
                    (donation_id, ngo["id"]),
                )
                assignment = cur.fetchone()

                # Reserve NGO capacity.
                cur.execute(
                    """
                    UPDATE ngos
                    SET capacity_available_kg =
                        capacity_available_kg - %s
                    WHERE id = %s
                    """,
                    (donation["food_quantity_kg"], ngo["id"]),
                )

                # Update donation status.
                cur.execute(
                    """
                    UPDATE donations
                    SET status = 'assigned'
                    WHERE id = %s
                    """,
                    (donation_id,),
                )

        return {
            "message": "Donation assigned successfully",
            "assignment_id": assignment["id"],
            "donation_id": donation_id,
            "ngo_id": ngo["id"],
            "ngo_name": ngo["name"],
            "assignment_status": "pending",
            "assigned_at": assignment["assigned_at"],
        }

    except psycopg.Error:
        logger.exception("Database error during NGO assignment")
        raise HTTPException(
            status_code=503,
            detail="Unable to assign donation right now.",
        )


# Role-based portal endpoints (auth, donor, NGO, alerts)
from app.routers.portal import router as portal_router
app.include_router(portal_router)
