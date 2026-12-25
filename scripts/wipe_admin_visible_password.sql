-- Opt-in wipe of leftover plaintext passwords.
-- NOT run by deploy. Run manually on the live DB after this PR is live if
-- you want historical user_accounts.admin_visible_password values gone.
-- No schema change.

UPDATE user_accounts SET admin_visible_password = NULL;
