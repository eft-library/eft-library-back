BEGIN;

LOCK TABLE bosses IN ACCESS EXCLUSIVE MODE;
LOCK TABLE boss_manual_details IN SHARE MODE;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM bosses b
        LEFT JOIN boss_manual_details m ON m.boss_id = b.id
        WHERE (b.name_ko IS NOT NULL AND m.name_ko IS NULL)
           OR (b.name_ja IS NOT NULL AND m.name_ja IS NULL)
    ) THEN
        RAISE EXCEPTION 'Legacy boss names are missing from boss_manual_details';
    END IF;
END;
$$;

create or replace view boss_definitions_effective as
select b.id,
       b.name_en,
       m.name_ko,
       m.name_ja,
       m.is_boss,
       m.parent_boss_id,
       m.faction,
       b.image,
       b.normalized_name,
       b.health_total,
       m.health_image,
       b.head_hp,
       b.thorax_hp,
       b.stomach_hp,
       b.left_arm_hp,
       b.right_arm_hp,
       b.left_leg_hp,
       b.right_leg_hp,
       m.guide_en,
       m.guide_ko,
       m.guide_ja,
       m.sort_order,
       b.update_time
from bosses b
left join boss_manual_details m on m.boss_id = b.id;

ALTER TABLE bosses
    DROP COLUMN name_ko,
    DROP COLUMN name_ja RESTRICT;

COMMIT;
