begin transaction isolation level repeatable read;

-- 20261130_task_tables_allow_missing_skill_translations.sql 적용 후 실행한다.
-- 기존 퀘스트 데이터의 초기 복사. 이미 입력된 대상 행은 보존한다.
-- 수동 등록 후보는 확인된 ID 접두사를 사용한다.
-- 이름·설명 번역의 출처는 기존 행만으로 확인할 수 없어 본문에 유지한다.
-- 레거시 목표 연결은 objective_id를 공유한 각 목표에 연결한다.

insert into task_manual_overrides (
    task_id, guide_en, guide_ko, guide_ja, affinity_type, is_use, sort_order, update_time
)
select id, guide_en, guide_ko, guide_ja, affinity_type, is_use, sort_order, update_time
from quests
where guide_en is not null or guide_ko is not null or guide_ja is not null
   or affinity_type is not null or not is_use or sort_order is not null
on conflict do nothing;

insert into task_manual_objective_overrides (task_id, objective_id, is_use, update_time)
select quest_id, objective_id, is_use, update_time
from quest_objectives
where not is_use
on conflict do nothing;

insert into task_definitions (
    id, normalized_name, name_en, name_ko, name_ja, trader_id, experience, delay_max, delay_min,
    kappa_required, min_player_level, wiki_url, update_time
)
select q.id, q.normalized_name, q.name_en, q.name_ko, q.name_ja, q.trader_id, q.experience,
       q.delay_max, q.delay_min, q.kappa_required, q.min_player_level, q.wiki_url, q.update_time
from quests q
where not (q.id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_relations (
    task_id, related_task_id, relation_type, sort_order
)
select q.quest_id, q.related_quest_id, q.relation_type, q.sort_order
from quest_relations q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-' or q.related_quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_objectives (
    objective_id, task_id, type, description_en, description_ko, description_ja, count,
    found_in_raid, optional, sort_order, update_time
)
select q.objective_id, q.quest_id, q.type, q.description_en, q.description_ko, q.description_ja,
       q.count, q.found_in_raid, q.optional, q.sort_order, q.update_time
from quest_objectives q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-' or q.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_objective_items (
    task_id, objective_id, item_id, item_type, sort_order
)
select o.quest_id, q.objective_id, q.item_id, q.item_type, q.sort_order
from quest_objective_items q
join quest_objectives o on o.objective_id = q.objective_id
where not (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_objective_required_keys (
    task_id, objective_id, key_id
)
select o.quest_id, q.objective_id, q.key_id
from quest_objective_required_keys q
join quest_objectives o on o.objective_id = q.objective_id
where not (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-'
    or (q.objective_id, q.key_id) = ('64f732240e186112c4455d84', '64ccc246ff54fb38131acf29'))
on conflict do nothing;

insert into task_objective_maps (
    task_id, objective_id, map_id, sort_order
)
select o.quest_id, q.objective_id, q.map_id, q.sort_order
from quest_objective_maps q
join quest_objectives o on o.objective_id = q.objective_id
where not (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_finish_reward_skills (
    task_id, name_en, name_ko, name_ja, skill_level, sort_order
)
select q.quest_id, q.name_en, q.name_ko, q.name_ja, q.skill_level, q.sort_order
from quest_finish_reward_skills q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_finish_reward_trader_standing (
    task_id, trader_id, standing, sort_order
)
select q.quest_id, q.trader_id, q.standing, q.sort_order
from quest_finish_reward_trader_standing q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_finish_reward_offer_unlock (
    task_id, offer_id, trader_id, item_id, level, sort_order
)
select q.quest_id, q.offer_id, q.trader_id, q.item_id, q.level, q.sort_order
from quest_finish_reward_offer_unlock q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_finish_reward_items (
    task_id, item_id, quantity, sort_order
)
select q.quest_id, q.item_id, q.quantity, q.sort_order
from quest_finish_reward_items q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_finish_reward_craft_unlocks (
    task_id, craft_id, station_level, sort_order
)
select q.quest_id, q.craft_id, q.station_level, q.sort_order
from quest_finish_reward_craft_unlocks q
where not (q.quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_manual_definitions (
    id, normalized_name, name_en, name_ko, name_ja, trader_id, experience, delay_max, delay_min,
    kappa_required, min_player_level, wiki_url, update_time
)
select q.id, q.normalized_name, q.name_en, q.name_ko, q.name_ja, q.trader_id, q.experience,
       q.delay_max, q.delay_min, q.kappa_required, q.min_player_level, q.wiki_url, q.update_time
from quests q
where q.id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

insert into task_manual_relations (
    task_id, related_task_id, relation_type, sort_order
)
select q.quest_id, q.related_quest_id, q.relation_type, q.sort_order
from quest_relations q
where (q.quest_id ~ '^(seasons1|temporary|rework)-' or q.related_quest_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_manual_objectives (
    objective_id, task_id, type, description_en, description_ko, description_ja, count,
    found_in_raid, optional, sort_order, update_time
)
select q.objective_id, q.quest_id, q.type, q.description_en, q.description_ko, q.description_ja,
       q.count, q.found_in_raid, q.optional, q.sort_order, q.update_time
from quest_objectives q
where (q.quest_id ~ '^(seasons1|temporary|rework)-' or q.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_manual_objective_items (
    task_id, objective_id, item_id, item_type, sort_order
)
select o.quest_id, q.objective_id, q.item_id, q.item_type, q.sort_order
from quest_objective_items q
join quest_objectives o on o.objective_id = q.objective_id
where (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_manual_objective_required_keys (
    task_id, objective_id, key_id
)
select o.quest_id, q.objective_id, q.key_id
from quest_objective_required_keys q
join quest_objectives o on o.objective_id = q.objective_id
where (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-'
    or (q.objective_id, q.key_id) = ('64f732240e186112c4455d84', '64ccc246ff54fb38131acf29'))
on conflict do nothing;

insert into task_manual_objective_maps (
    task_id, objective_id, map_id, sort_order
)
select o.quest_id, q.objective_id, q.map_id, q.sort_order
from quest_objective_maps q
join quest_objectives o on o.objective_id = q.objective_id
where (o.quest_id ~ '^(seasons1|temporary|rework)-' or o.objective_id ~ '^(seasons1|temporary|rework)-')
on conflict do nothing;

insert into task_manual_finish_reward_skills (
    task_id, name_en, name_ko, name_ja, skill_level, sort_order
)
select q.quest_id, q.name_en, q.name_ko, q.name_ja, q.skill_level, q.sort_order
from quest_finish_reward_skills q
where q.quest_id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

insert into task_manual_finish_reward_trader_standing (
    task_id, trader_id, standing, sort_order
)
select q.quest_id, q.trader_id, q.standing, q.sort_order
from quest_finish_reward_trader_standing q
where q.quest_id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

insert into task_manual_finish_reward_offer_unlock (
    task_id, offer_id, trader_id, item_id, level, sort_order
)
select q.quest_id, q.offer_id, q.trader_id, q.item_id, q.level, q.sort_order
from quest_finish_reward_offer_unlock q
where q.quest_id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

insert into task_manual_finish_reward_items (
    task_id, item_id, quantity, sort_order
)
select q.quest_id, q.item_id, q.quantity, q.sort_order
from quest_finish_reward_items q
where q.quest_id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

insert into task_manual_finish_reward_craft_unlocks (
    task_id, craft_id, station_level, sort_order
)
select q.quest_id, q.craft_id, q.station_level, q.sort_order
from quest_finish_reward_craft_unlocks q
where q.quest_id ~ '^(seasons1|temporary|rework)-'
on conflict do nothing;

commit;
