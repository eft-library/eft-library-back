BEGIN;

create table if not exists live_map_drawings
(
    user_email text not null references user_info(email) on delete cascade,
    floor_id text not null references live_map_floors(id) on delete cascade,
    strokes jsonb not null check (jsonb_typeof(strokes) = 'array'),
    version bigint not null check (version > 0),
    update_time timestamptz not null default now(),
    primary key (user_email, floor_id)
);
create index if not exists idx_live_map_drawings_floor on live_map_drawings(floor_id);

COMMIT;
