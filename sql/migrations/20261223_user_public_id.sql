-- Public member id used by API responses instead of the account email.
-- Run before deploying the backend. Safe to run repeatedly.
BEGIN;
SET LOCAL lock_timeout = '5s';
ALTER TABLE user_info ADD COLUMN IF NOT EXISTS public_id uuid NOT NULL DEFAULT gen_random_uuid();
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_info_public_id ON user_info(public_id);
COMMIT;
