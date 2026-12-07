begin;

-- 서비스용 태스크 조회. 동일한 키의 수동 행을 우선한다.

create or replace view task_definitions_effective as
select base.id,
       base.normalized_name,
       coalesce(o.name_en, base.name_en) as name_en,
       coalesce(o.name_ko, base.name_ko) as name_ko,
       coalesce(o.name_ja, base.name_ja) as name_ja,
       base.trader_id,
       base.experience,
       base.delay_max,
       base.delay_min,
       base.kappa_required,
       base.min_player_level,
       base.wiki_url,
       greatest(base.update_time, o.update_time) as update_time,
       o.guide_en,
       o.guide_ko,
       o.guide_ja,
       o.affinity_type,
       coalesce(o.is_use, true) as is_use,
       o.sort_order
from (
    select m.*
    from task_manual_definitions m
    union all
    select a.*
    from task_definitions a
    where not exists (
        select 1 from task_manual_definitions m
        where m.id = a.id
    )
) base
left join task_manual_overrides o on o.task_id = base.id;

create or replace view task_objectives_effective as
select base.objective_id,
       base.task_id as quest_id,
       base.type,
       coalesce(o.description_en, base.description_en) as description_en,
       coalesce(o.description_ko, base.description_ko) as description_ko,
       coalesce(o.description_ja, base.description_ja) as description_ja,
       base.count,
       base.found_in_raid,
       base.optional,
       base.sort_order,
       greatest(base.update_time, o.update_time) as update_time,
       coalesce(o.is_use, true) as is_use
from (
    select m.*
    from task_manual_objectives m
    union all
    select a.*
    from task_objectives a
    where not exists (
        select 1 from task_manual_objectives m
        where m.task_id = a.task_id
          and m.objective_id = a.objective_id
    )
) base
left join task_manual_objective_overrides o
    on o.task_id = base.task_id and o.objective_id = base.objective_id;

create or replace view task_relations_effective as
select task_id as quest_id,
       related_task_id as related_quest_id,
       relation_type,
       sort_order
from (
    select m.*
    from task_manual_relations m
    union all
    select a.*
    from task_relations a
    where not exists (
        select 1 from task_manual_relations m
        where m.task_id = a.task_id
          and m.related_task_id = a.related_task_id
          and m.relation_type = a.relation_type
    )
) base;

create or replace view task_objective_items_effective as
select task_id as quest_id,
       objective_id,
       item_id,
       item_type,
       sort_order
from (
    select m.*
    from task_manual_objective_items m
    union all
    select a.*
    from task_objective_items a
    where not exists (
        select 1 from task_manual_objective_items m
        where m.task_id = a.task_id
          and m.objective_id = a.objective_id
          and m.item_id = a.item_id
          and m.item_type = a.item_type
    )
) base;

create or replace view task_objective_maps_effective as
select task_id as quest_id,
       objective_id,
       map_id,
       sort_order
from (
    select m.*
    from task_manual_objective_maps m
    union all
    select a.*
    from task_objective_maps a
    where not exists (
        select 1 from task_manual_objective_maps m
        where m.task_id = a.task_id
          and m.objective_id = a.objective_id
          and m.map_id = a.map_id
    )
) base;

create or replace view task_objective_required_keys_effective as
select task_id as quest_id,
       objective_id,
       key_id
from (
    select m.*
    from task_manual_objective_required_keys m
    union all
    select a.*
    from task_objective_required_keys a
    where not exists (
        select 1 from task_manual_objective_required_keys m
        where m.task_id = a.task_id
          and m.objective_id = a.objective_id
          and m.key_id = a.key_id
    )
) base;

create or replace view task_finish_reward_items_effective as
select task_id as quest_id,
       item_id,
       quantity,
       sort_order
from (
    select m.*
    from task_manual_finish_reward_items m
    union all
    select a.*
    from task_finish_reward_items a
    where not exists (
        select 1 from task_manual_finish_reward_items m
        where m.task_id = a.task_id
          and m.item_id = a.item_id
    )
) base;

create or replace view task_finish_reward_skills_effective as
select task_id as quest_id,
       name_en,
       name_ko,
       name_ja,
       skill_level,
       sort_order
from (
    select m.*
    from task_manual_finish_reward_skills m
    union all
    select a.*
    from task_finish_reward_skills a
    where not exists (
        select 1 from task_manual_finish_reward_skills m
        where m.task_id = a.task_id
          and m.name_en = a.name_en
          and m.name_ko is not distinct from a.name_ko
          and m.name_ja is not distinct from a.name_ja
    )
) base;

create or replace view task_finish_reward_trader_standing_effective as
select task_id as quest_id,
       trader_id,
       standing,
       sort_order
from (
    select m.*
    from task_manual_finish_reward_trader_standing m
    union all
    select a.*
    from task_finish_reward_trader_standing a
    where not exists (
        select 1 from task_manual_finish_reward_trader_standing m
        where m.task_id = a.task_id
          and m.trader_id = a.trader_id
    )
) base;

create or replace view task_finish_reward_offer_unlock_effective as
select task_id as quest_id,
       offer_id,
       trader_id,
       item_id,
       level,
       sort_order
from (
    select m.*
    from task_manual_finish_reward_offer_unlock m
    union all
    select a.*
    from task_finish_reward_offer_unlock a
    where not exists (
        select 1 from task_manual_finish_reward_offer_unlock m
        where m.task_id = a.task_id
          and m.offer_id = a.offer_id
          and m.item_id = a.item_id
    )
) base;

create or replace view task_finish_reward_craft_unlocks_effective as
select task_id as quest_id,
       craft_id,
       station_level,
       sort_order
from (
    select m.*
    from task_manual_finish_reward_craft_unlocks m
    union all
    select a.*
    from task_finish_reward_craft_unlocks a
    where not exists (
        select 1 from task_manual_finish_reward_craft_unlocks m
        where m.task_id = a.task_id
          and m.craft_id = a.craft_id
    )
) base;

commit;
