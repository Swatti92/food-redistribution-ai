-- Additive migration: lets the NGO workspace measure response time and collection history.
ALTER TABLE donation_assignments ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS idx_assignments_ngo_status ON donation_assignments (ngo_id, assignment_status);
