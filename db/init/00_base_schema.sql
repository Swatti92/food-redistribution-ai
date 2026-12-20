-- Base tables the app expects BEFORE the numbered migrations run.
-- Reconstructed from the application code so CI and Docker can start from an empty database.
-- (If you exported your real schema with pg_dump, compare it with this file.)
CREATE TABLE IF NOT EXISTS ngos (
    id                    SERIAL PRIMARY KEY,
    name                  TEXT NOT NULL,
    capacity_available_kg NUMERIC NOT NULL DEFAULT 0,
    efficiency            NUMERIC NOT NULL DEFAULT 0.5,
    is_active             BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS donations (
    id                            SERIAL PRIMARY KEY,
    donor_name                    TEXT,
    food_type                     TEXT NOT NULL,
    time_to_expiry_hours          NUMERIC,
    food_quantity_kg              NUMERIC,
    ngo_capacity_available_kg     NUMERIC,
    perishability_score           INTEGER,
    estimated_delivery_time_hours NUMERIC,
    distance_km                   NUMERIC,
    traffic_score                 NUMERIC,
    weather_risk                  NUMERIC,
    ngo_efficiency                NUMERIC,
    urgency_probability           NUMERIC,
    is_urgent                     BOOLEAN NOT NULL DEFAULT FALSE,
    status                        TEXT NOT NULL DEFAULT 'available'
        CHECK (status IN ('available', 'assigned', 'completed', 'cancelled')),
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS donation_assignments (
    id                SERIAL PRIMARY KEY,
    donation_id       INTEGER NOT NULL REFERENCES donations(id),
    ngo_id            INTEGER NOT NULL REFERENCES ngos(id),
    assignment_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (assignment_status IN ('pending', 'accepted')),
    assigned_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
