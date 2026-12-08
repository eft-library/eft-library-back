BEGIN;

LOCK TABLE bosses IN ACCESS EXCLUSIVE MODE;
LOCK TABLE boss_manual_details IN SHARE MODE;

-- Recheck the copied fields before removing the legacy columns.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM bosses b
        LEFT JOIN boss_manual_details m ON m.boss_id = b.id
        WHERE (b.guide_en, b.guide_ko, b.guide_ja, b.health_image, b.is_boss, b.parent_boss_id, b.faction, b.sort_order)
            IS DISTINCT FROM
              (m.guide_en, m.guide_ko, m.guide_ja, m.health_image, m.is_boss, m.parent_boss_id, m.faction, m.sort_order)
    ) THEN
        RAISE EXCEPTION 'Legacy boss fields differ from boss_manual_details';
    END IF;
END;
$$;

ALTER TABLE bosses
    DROP COLUMN guide_en,
    DROP COLUMN guide_ko,
    DROP COLUMN guide_ja,
    DROP COLUMN health_image,
    DROP COLUMN is_boss,
    DROP COLUMN parent_boss_id,
    DROP COLUMN faction,
    DROP COLUMN sort_order RESTRICT;

COMMIT;
