BEGIN;

create table if not exists boss_manual_details (
    boss_id text primary key references bosses(id) on delete cascade,
    name_ko text,
    name_ja text,
    is_boss boolean,
    parent_boss_id text,
    faction text,
    health_image text,
    guide_en text,
    guide_ko text,
    guide_ja text,
    sort_order integer
);

create or replace view boss_definitions_effective as
select b.id,
       b.name_en,
       coalesce(m.name_ko, b.name_ko) as name_ko,
       coalesce(m.name_ja, b.name_ja) as name_ja,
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

-- 기존 번역은 원본에 유지하고, 기획자 전용 필드만 복사한다.
insert into boss_manual_details (
    boss_id, is_boss, parent_boss_id, faction, health_image,
    guide_en, guide_ko, guide_ja, sort_order
)
select id, is_boss, parent_boss_id, faction, health_image,
       guide_en, guide_ko, guide_ja, sort_order
from bosses
where is_boss is not null or parent_boss_id is not null or faction is not null
   or health_image is not null or guide_en is not null or guide_ko is not null
   or guide_ja is not null or sort_order is not null
on conflict (boss_id) do nothing;

COMMIT;
