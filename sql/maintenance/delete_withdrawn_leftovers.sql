-- Personal records left behind by members who already withdrew. Run once.
-- Check the counts first; COMMIT only when they look right.
BEGIN;
DELETE FROM user_location_request r WHERE r.email IS NOT NULL AND NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM where_am_i_raid_state_events r WHERE r.email IS NOT NULL AND NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_hideout r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_progress_item r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_roadmap r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_kord_breach_preset_modifier r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_kord_breach_preset r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
DELETE FROM user_notifications r WHERE NOT EXISTS (SELECT 1 FROM user_info u WHERE u.email = r.email);
COMMIT;
