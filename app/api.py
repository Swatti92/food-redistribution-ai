
import logging
from pathlib import Path
from typing import Literal, Optional

import joblib
import pandas as pd
import psycopg
from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_role
from app.db import get_connection
from app.matching import (
    close_assignment,
    log_event,
    normalize_category,
    offer_to_best,
)
from src.features.feature_engineering import build_features


# --------------------------------------------------
# Configuration and model loading
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

model = joblib.load(BASE_DIR / "artifacts" / "models" / "model.pkl")
threshold = joblib.load(BASE_DIR / "artifacts" / "models" / "threshold.pkl")

app = FastAPI(title="Food Redistribution AI API")

# Legacy endpoints are for administrators only.
ADMIN_ONLY = [Depends(require_role("admin"))]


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


class DonationStatusUpdate(BaseModel):
    status: Literal["available", "assigned", "completed", "cancelled"]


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
# Create donation and automatically match an NGO
# --------------------------------------------------

@app.post(
    "/donations",
    status_code=status.HTTP_201_CREATED,
    dependencies=ADMIN_ONLY,
)
def create_donation(data: DonationCreate):
    try:
        prediction_input = DonationInput(
            **data.model_dump(include=set(DonationInput.model_fields))
        )

        probability, prediction = predict_urgency(prediction_input)

        # Infer a usable category from the supplied food type.
        category = normalize_category(food_type=data.food_type)

        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO donations (
                        donor_name,
                        food_type,
                        food_category,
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
                        %s, %s, %s, %s, %s, %s, %s
                    )
                    RETURNING id
                    """,
                    (
                        data.donor_name,
                        data.food_type,
                        category,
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

                saved = cur.fetchone()
                donation_id = saved["id"]

                # Use the same matching engine as the donor and admin portals.
                offer_to_best(cur, donation_id)

                cur.execute(
                    """
                    SELECT id, status, food_category, created_at
                    FROM donations
                    WHERE id = %s
                    """,
                    (donation_id,),
                )
                donation = cur.fetchone()

                cur.execute(
                    """
                    SELECT
                        da.id AS assignment_id,
                        da.assignment_status,
                        da.assigned_at,
                        n.id AS ngo_id,
                        n.name AS ngo_name
                    FROM donation_assignments da
                    JOIN ngos n ON n.id = da.ngo_id
                    WHERE da.donation_id = %s
                    ORDER BY da.id DESC
                    LIMIT 1
                    """,
                    (donation_id,),
                )
                assignment = cur.fetchone()

        return {
            "message": "Donation created successfully",
            "donation": {
                "id": donation_id,
                "donor_name": data.donor_name,
                "food_type": data.food_type,
                "food_category": donation["food_category"],
                "status": donation["status"],
                "urgency_probability": probability,
                "is_urgent": prediction,
                "created_at": donation["created_at"],
            },
            "matching": {
                "matched": bool(
                    assignment
                    and assignment["assignment_status"] == "pending"
                ),
                "assignment_id": (
                    assignment["assignment_id"] if assignment else None
                ),
                "ngo_id": assignment["ngo_id"] if assignment else None,
                "ngo_name": assignment["ngo_name"] if assignment else None,
                "assignment_status": (
                    assignment["assignment_status"] if assignment else None
                ),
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


# --------------------------------------------------
# List donations
# --------------------------------------------------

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


# --------------------------------------------------
# Get one donation
# --------------------------------------------------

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


# --------------------------------------------------
# Update donation status
# --------------------------------------------------


@app.patch("/donations/{donation_id}/status", dependencies=ADMIN_ONLY)
def update_donation_status(
    donation_id: int,
    data: DonationStatusUpdate,
):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:

                # Lock the donation so concurrent updates cannot conflict.
                cur.execute(
                    """
                    SELECT id, status
                    FROM donations
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (donation_id,),
                )
                donation = cur.fetchone()

                if donation is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Donation not found",
                    )

                # Find the latest active NGO assignment.
                cur.execute(
                    """
                    SELECT id, assignment_status, ngo_id
                    FROM donation_assignments
                    WHERE donation_id = %s
                      AND assignment_status IN ('pending', 'accepted')
                    ORDER BY assigned_at DESC, id DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    (donation_id,),
                )
                assignment = cur.fetchone()

                # An assigned donation must have an active assignment.
                if data.status == "assigned" and assignment is None:
                    raise HTTPException(
                        status_code=409,
                        detail="Cannot mark this donation assigned without an active NGO assignment.",
                    )

                # Cancellation or reopening closes the active assignment
                # and releases its reserved NGO capacity.
                if data.status in ("cancelled", "available") and assignment:
                    result = close_assignment(
                        cur,
                        assignment["id"],
                        "cancelled",
                        donation_status=data.status,
                        event=(
                            "admin_cancelled"
                            if data.status == "cancelled"
                            else "admin_reopened"
                        ),
                        detail=(
                            "Cancelled by administrator"
                            if data.status == "cancelled"
                            else "Reopened by administrator"
                        ),
                        only_if=assignment["assignment_status"],
                    )

                    if result is None:
                        raise HTTPException(
                            status_code=409,
                            detail="The assignment changed. Please refresh and try again.",
                        )

                # Completion updates the assignment and donation,
                # but deliberately keeps NGO capacity reserved.
                elif data.status == "completed" and assignment:
                    cur.execute(
                        """
                        UPDATE donation_assignments
                        SET assignment_status = 'completed',
                            completed_at = now()
                        WHERE id = %s
                          AND assignment_status IN ('pending', 'accepted')
                        RETURNING id
                        """,
                        (assignment["id"],),
                    )

                    if cur.fetchone() is None:
                        raise HTTPException(
                            status_code=409,
                            detail="The assignment changed. Please refresh and try again.",
                        )

                    cur.execute(
                        """
                        UPDATE donations
                        SET status = 'completed'
                        WHERE id = %s
                        """,
                        (donation_id,),
                    )

                    log_event(
                        cur,
                        donation_id,
                        "admin_completed",
                        "Marked completed by administrator",
                        assignment["ngo_id"],
                    )

                else:
                    # Handle status updates when no active assignment
                    # needs to be closed.
                    cur.execute(
                        """
                        UPDATE donations
                        SET status = %s
                        WHERE id = %s
                        """,
                        (data.status, donation_id),
                    )

                    event_name = {
                        "available": "admin_reopened",
                        "assigned": "admin_assigned",
                        "completed": "admin_completed",
                        "cancelled": "admin_cancelled",
                    }[data.status]

                    log_event(
                        cur,
                        donation_id,
                        event_name,
                        "Donation status updated by administrator",
                        assignment["ngo_id"] if assignment else None,
                    )

                cur.execute(
                    """
                    SELECT id, donor_name, food_type, status
                    FROM donations
                    WHERE id = %s
                    """,
                    (donation_id,),
                )
                updated_donation = cur.fetchone()

        return {
            "message": "Donation status updated successfully",
            "donation": updated_donation,
        }

    except psycopg.Error:
        logger.exception("Database error while updating donation")
        raise HTTPException(
            status_code=503,
            detail="Unable to update donation right now.",
        )

# --------------------------------------------------
# Manually request matching for an available donation
# --------------------------------------------------

@app.post(
    "/donations/{donation_id}/assign",
    dependencies=ADMIN_ONLY,
)
def assign_donation(donation_id: int):
    assignment = None

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, status
                    FROM donations
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (donation_id,),
                )
                donation = cur.fetchone()

                if donation is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Donation not found",
                    )

                if donation["status"] != "available":
                    raise HTTPException(
                        status_code=409,
                        detail="Only available donations can be assigned",
                    )

                # Start a fresh matching round using the common engine.
                offer_to_best(cur, donation_id, ignore_history=True)

                cur.execute(
                    """
                    SELECT
                        da.id AS assignment_id,
                        da.assignment_status,
                        da.assigned_at,
                        n.id AS ngo_id,
                        n.name AS ngo_name
                    FROM donation_assignments da
                    JOIN ngos n ON n.id = da.ngo_id
                    WHERE da.donation_id = %s
                    ORDER BY da.id DESC
                    LIMIT 1
                    """,
                    (donation_id,),
                )
                assignment = cur.fetchone()

        # Raise after the transaction exits so unmatched-event updates
        # from the matching engine are not rolled back.
        if (
            assignment is None
            or assignment["assignment_status"] != "pending"
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "No suitable NGO is currently available for this donation. "
                    "It remains available for further matching if it has not expired."
                ),
            )

        return {
            "message": "Donation assigned successfully",
            "assignment_id": assignment["assignment_id"],
            "donation_id": donation_id,
            "ngo_id": assignment["ngo_id"],
            "ngo_name": assignment["ngo_name"],
            "assignment_status": assignment["assignment_status"],
            "assigned_at": assignment["assigned_at"],
        }

    except psycopg.Error:
        logger.exception("Database error during NGO assignment")
        raise HTTPException(
            status_code=503,
            detail="Unable to assign donation right now.",
        )


# --------------------------------------------------
# Role-based portal endpoints
# --------------------------------------------------

from app.routers.portal import router as portal_router

app.include_router(portal_router)
