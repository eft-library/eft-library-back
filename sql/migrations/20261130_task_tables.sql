begin;

-- 태스크 저장소를 추가한다. 기존 quests 계열은 전환 기간 동안 계속 사용한다.
-- ID는 기존 값을 유지한다. 수동 행은 수집 태스크나 목표에도 연결할 수 있다.
-- 목표 하위 연결은 task_id와 objective_id를 함께 써서 공유 ID를 구별한다.

-- Airflow 수집 데이터

create table if not exists task_definitions (
    id text primary key,
    normalized_name text,
    name_en text,
    name_ko text,
    name_ja text,
    trader_id text,
    experience integer,
    delay_max integer,
    delay_min integer,
    kappa_required boolean,
    min_player_level integer,
    wiki_url text,
    update_time timestamptz default now()
);

create table if not exists task_relations (
    task_id text,
    related_task_id text,
    relation_type text, -- require(선행), next(후행)
    sort_order integer,
    primary key (task_id, related_task_id, relation_type)
);
create index if not exists idx_task_relations_task_id on task_relations (task_id);
create index if not exists idx_task_relations_relation_type on task_relations (relation_type);
create index if not exists idx_task_relations_related_task_id on task_relations(related_task_id);

create table if not exists task_objectives (
    objective_id text,
    task_id text,
    type text,
    description_en text,
    description_ko text,
    description_ja text,
    count integer,
    found_in_raid boolean,
    optional boolean not null default false,
    sort_order integer,
    update_time timestamptz default now(),
    primary key (objective_id, task_id)
);
create index if not exists idx_task_objectives_task_id on task_objectives (task_id);
create index if not exists idx_task_objectives_type on task_objectives (type);
create index if not exists idx_task_objectives_task_sort on task_objectives(task_id, sort_order, objective_id);

create table if not exists task_objective_items (
    task_id text,
    objective_id text,
    item_id text,
    item_type text, -- item/questItem/markerItem/requiredKey 등
    sort_order integer,
    primary key (task_id, objective_id, item_id, item_type)
);
create index if not exists idx_task_objective_items_item_id on task_objective_items (item_id);

create table if not exists task_objective_required_keys (
    task_id text,
    objective_id text,
    key_id text,
    primary key (task_id, objective_id, key_id)
);

create table if not exists task_objective_maps (
    task_id text,
    objective_id text,
    map_id text,
    sort_order integer,
    primary key (task_id, objective_id, map_id)
);
create index if not exists idx_task_objective_maps_map_id on task_objective_maps (map_id);

create table if not exists task_finish_reward_skills (
    task_id text,
    name_en text,
    name_ko text,
    name_ja text,
    skill_level numeric,
    sort_order integer,
    primary key (task_id, name_en, name_ko, name_ja)
);
create index if not exists idx_task_finish_reward_skills_task_id on task_finish_reward_skills (task_id);

create table if not exists task_finish_reward_trader_standing (
    task_id text,
    trader_id text,
    standing numeric,
    sort_order integer,
    primary key (task_id, trader_id)
);
create index if not exists idx_task_finish_reward_trader_standing_task_id on task_finish_reward_trader_standing (task_id);

create table if not exists task_finish_reward_offer_unlock (
    task_id text,
    offer_id text,
    trader_id text,
    item_id text,
    level integer,
    sort_order integer,
    primary key (task_id, offer_id, item_id)
);
create index if not exists idx_task_finish_reward_offer_unlock_task_id on task_finish_reward_offer_unlock (task_id);

create table if not exists task_finish_reward_items (
    task_id text,
    item_id text,
    quantity integer,
    sort_order integer,
    primary key (task_id, item_id)
);
create index if not exists idx_task_finish_reward_items_task_id on task_finish_reward_items (task_id);
create index if not exists idx_task_finish_reward_items_item_id on task_finish_reward_items (item_id);

create table if not exists task_finish_reward_craft_unlocks (
    task_id text,
    craft_id text,
    station_level integer,
    sort_order integer,
    primary key (task_id, craft_id)
);
create index if not exists idx_task_finish_reward_craft_unlocks_task_id on task_finish_reward_craft_unlocks (task_id);
create index if not exists idx_task_finish_reward_craft_unlocks_craft_id on task_finish_reward_craft_unlocks (craft_id);

-- 기획자 직접 등록 데이터

create table if not exists task_manual_definitions (
    id text primary key,
    normalized_name text,
    name_en text,
    name_ko text,
    name_ja text,
    trader_id text,
    experience integer,
    delay_max integer,
    delay_min integer,
    kappa_required boolean,
    min_player_level integer,
    wiki_url text,
    update_time timestamptz default now()
);

create table if not exists task_manual_relations (
    task_id text,
    related_task_id text,
    relation_type text, -- require(선행), next(후행)
    sort_order integer,
    primary key (task_id, related_task_id, relation_type)
);
create index if not exists idx_task_manual_relations_task_id on task_manual_relations (task_id);
create index if not exists idx_task_manual_relations_relation_type on task_manual_relations (relation_type);
create index if not exists idx_task_manual_relations_related_task_id on task_manual_relations(related_task_id);

create table if not exists task_manual_objectives (
    objective_id text,
    task_id text,
    type text,
    description_en text,
    description_ko text,
    description_ja text,
    count integer,
    found_in_raid boolean,
    optional boolean not null default false,
    sort_order integer,
    update_time timestamptz default now(),
    primary key (objective_id, task_id)
);
create index if not exists idx_task_manual_objectives_task_id on task_manual_objectives (task_id);
create index if not exists idx_task_manual_objectives_type on task_manual_objectives (type);
create index if not exists idx_task_manual_objectives_task_sort on task_manual_objectives(task_id, sort_order, objective_id);

create table if not exists task_manual_objective_items (
    task_id text,
    objective_id text,
    item_id text,
    item_type text, -- item/questItem/markerItem/requiredKey 등
    sort_order integer,
    primary key (task_id, objective_id, item_id, item_type)
);
create index if not exists idx_task_manual_objective_items_item_id on task_manual_objective_items (item_id);

create table if not exists task_manual_objective_required_keys (
    task_id text,
    objective_id text,
    key_id text,
    primary key (task_id, objective_id, key_id)
);

create table if not exists task_manual_objective_maps (
    task_id text,
    objective_id text,
    map_id text,
    sort_order integer,
    primary key (task_id, objective_id, map_id)
);
create index if not exists idx_task_manual_objective_maps_map_id on task_manual_objective_maps (map_id);

create table if not exists task_manual_finish_reward_skills (
    task_id text,
    name_en text,
    name_ko text,
    name_ja text,
    skill_level numeric,
    sort_order integer,
    primary key (task_id, name_en, name_ko, name_ja)
);
create index if not exists idx_task_manual_finish_reward_skills_task_id on task_manual_finish_reward_skills (task_id);

create table if not exists task_manual_finish_reward_trader_standing (
    task_id text,
    trader_id text,
    standing numeric,
    sort_order integer,
    primary key (task_id, trader_id)
);
create index if not exists idx_task_manual_finish_reward_trader_standing_task_id on task_manual_finish_reward_trader_standing (task_id);

create table if not exists task_manual_finish_reward_offer_unlock (
    task_id text,
    offer_id text,
    trader_id text,
    item_id text,
    level integer,
    sort_order integer,
    primary key (task_id, offer_id, item_id)
);
create index if not exists idx_task_manual_finish_reward_offer_unlock_task_id on task_manual_finish_reward_offer_unlock (task_id);

create table if not exists task_manual_finish_reward_items (
    task_id text,
    item_id text,
    quantity integer,
    sort_order integer,
    primary key (task_id, item_id)
);
create index if not exists idx_task_manual_finish_reward_items_task_id on task_manual_finish_reward_items (task_id);
create index if not exists idx_task_manual_finish_reward_items_item_id on task_manual_finish_reward_items (item_id);

create table if not exists task_manual_finish_reward_craft_unlocks (
    task_id text,
    craft_id text,
    station_level integer,
    sort_order integer,
    primary key (task_id, craft_id)
);
create index if not exists idx_task_manual_finish_reward_craft_unlocks_task_id on task_manual_finish_reward_craft_unlocks (task_id);
create index if not exists idx_task_manual_finish_reward_craft_unlocks_craft_id on task_manual_finish_reward_craft_unlocks (craft_id);

-- 동일한 ID의 태스크나 목표에 기획자 값을 적용한다.
-- NULL인 편집 필드는 원본 값을 사용한다.
create table if not exists task_manual_overrides (
    task_id text primary key,
    name_en text,
    name_ko text,
    name_ja text,
    guide_en text,
    guide_ko text,
    guide_ja text,
    affinity_type text constraint task_manual_overrides_affinity_type_check
        check (affinity_type in ('level_1', 'level_2', 'level_3', 'level_4', 'main_quest')),
    is_use boolean,
    sort_order integer,
    update_time timestamptz default now()
);

create table if not exists task_manual_objective_overrides (
    task_id text,
    objective_id text,
    description_en text,
    description_ko text,
    description_ja text,
    is_use boolean,
    update_time timestamptz default now(),
    primary key (task_id, objective_id)
);

commit;
