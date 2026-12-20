-- Additive migration: nothing is dropped or deleted.
CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     TEXT,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'donor', 'ngo')),
    ngo_id        BIGINT REFERENCES ngos(id),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (role <> 'ngo' OR ngo_id IS NOT NULL)
);

ALTER TABLE donations ADD COLUMN IF NOT EXISTS donor_user_id BIGINT REFERENCES users(id);
CREATE INDEX IF NOT EXISTS idx_donations_donor_user ON donations(donor_user_id);

ALTER TABLE ngos ADD COLUMN IF NOT EXISTS city TEXT;

-- Usernames are case-insensitive: "Asha" and "asha" are the same account.
CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower_key ON users (lower(username));
