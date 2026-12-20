-- Additive migration for automatic matching. Nothing is deleted.
ALTER TABLE donations ADD COLUMN IF NOT EXISTS food_category   TEXT;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS pickup_address  TEXT;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS contact_phone   TEXT;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS city            TEXT;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS match_attempts  INTEGER NOT NULL DEFAULT 0;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS unmatched_at    TIMESTAMPTZ;
ALTER TABLE donations ADD COLUMN IF NOT EXISTS tried_since     TIMESTAMPTZ;  -- start of the current matching round

-- NULL = the NGO accepts every food category.
ALTER TABLE ngos ADD COLUMN IF NOT EXISTS accepted_categories TEXT[];

ALTER TABLE donation_assignments ADD COLUMN IF NOT EXISTS offer_expires_at TIMESTAMPTZ;
ALTER TABLE donation_assignments ADD COLUMN IF NOT EXISTS responded_at     TIMESTAMPTZ;

-- Audit trail: every step of every donation (shown to donors, used by admins).
CREATE TABLE IF NOT EXISTS donation_events (
    id          BIGSERIAL PRIMARY KEY,
    donation_id BIGINT NOT NULL REFERENCES donations(id),
    event       TEXT NOT NULL,
    detail      TEXT,
    ngo_id      BIGINT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_donation_events_donation ON donation_events(donation_id, created_at);

-- Allow the new assignment states (expired, declined, cancelled, ...).
-- Only replaces a CHECK on assignment_status with a wider one; existing rows are untouched.
DO $$
DECLARE c record;
BEGIN
    FOR c IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'donation_assignments'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%assignment_status%'
    LOOP
        EXECUTE format('ALTER TABLE donation_assignments DROP CONSTRAINT %I', c.conname);
    END LOOP;
    ALTER TABLE donation_assignments ADD CONSTRAINT donation_assignments_status_check
        CHECK (assignment_status IN ('pending','accepted','declined','expired','completed','cancelled'))
        NOT VALID;
END $$;
