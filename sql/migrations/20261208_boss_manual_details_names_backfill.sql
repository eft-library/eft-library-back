BEGIN;

INSERT INTO boss_manual_details AS manual (boss_id, name_ko, name_ja)
SELECT id, name_ko, name_ja
FROM bosses
WHERE name_ko IS NOT NULL OR name_ja IS NOT NULL
ON CONFLICT (boss_id) DO UPDATE
SET name_ko = COALESCE(manual.name_ko, EXCLUDED.name_ko),
    name_ja = COALESCE(manual.name_ja, EXCLUDED.name_ja)
WHERE (manual.name_ko IS NULL AND EXCLUDED.name_ko IS NOT NULL)
   OR (manual.name_ja IS NULL AND EXCLUDED.name_ja IS NOT NULL);

COMMIT;
