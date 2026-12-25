-- Invalidate every SailingSA web session (and remember-me, which is the same
-- user_sessions row with a 30-day cookie).
--
-- Do NOT run until AFTER the admin-auth api.py is live. Running this logs
-- everyone out, including super_admin. Re-login at https://sailingsa.co.za/login.html
--
-- From the live DB (psql as sailors_user), or:
--   python3 scripts/invalidate_all_sessions.py --execute
--
-- The Python wrapper is dry-run unless you pass --execute.

BEGIN;

-- logout_time may be missing on older schemas; the Python wrapper checks.
UPDATE public.user_sessions
SET expires_at = NOW() - INTERVAL '1 second'
WHERE expires_at > NOW()
   OR expires_at IS NULL;

COMMIT;
