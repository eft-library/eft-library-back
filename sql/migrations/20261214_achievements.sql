BEGIN;

-- 자동 수집 업적과 기획자 편집값은 같은 원천 ID로 연결한다.
create table if not exists achievements (
    id text primary key,
    normalized_name text,
    name_en text,
    name_ko text,
    name_ja text,
    description_en text,
    description_ko text,
    description_ja text,
    hidden boolean,
    side text,
    normalized_side text,
    rarity text,
    normalized_rarity text,
    players_completed_percent numeric,
    adjusted_players_completed_percent numeric,
    image_link text,
    update_time timestamptz default now()
);

-- 수집 전에도 기획자 데이터를 등록할 수 있도록 각 테이블을 독립적으로 적재한다.
create table if not exists achievement_manual (
    id text primary key,
    topic text check (topic in ('boss', 'combat', 'survive', 'story', 'quest',
                                'prestige', 'season', 'event', 'retired')),
    rarity text,
    hidden boolean,
    description_en text,
    description_ko text,
    description_ja text,
    notes_en jsonb check (jsonb_typeof(notes_en) = 'array'),
    notes_ko jsonb check (jsonb_typeof(notes_ko) = 'array'),
    notes_ja jsonb check (jsonb_typeof(notes_ja) = 'array'),
    rewards_en jsonb check (jsonb_typeof(rewards_en) = 'array'),
    rewards_ko jsonb check (jsonb_typeof(rewards_ko) = 'array'),
    rewards_ja jsonb check (jsonb_typeof(rewards_ja) = 'array'),
    event_en text,
    event_ko text,
    event_ja text,
    event_quest text,
    event_quest_link text,
    links jsonb check (jsonb_typeof(links) = 'array'),
    sort_order integer,
    update_time timestamptz default now()
);

COMMIT;
