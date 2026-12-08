BEGIN;

create table if not exists live_map_manual_static_points
(
    id text primary key,
    map_id text,
    floor_id text,
    category text,
    name_en text,
    name_ko text,
    name_ja text,
    description_en text,
    description_ko text,
    description_ja text,
    image text,
    x numeric,
    z numeric,
    metadata jsonb,
    is_use boolean default false,
    sort_order integer,
    update_time timestamptz default now()
);
create index if not exists idx_live_map_manual_static_map_id on live_map_manual_static_points(map_id);
create index if not exists idx_live_map_manual_static_category on live_map_manual_static_points(category);
create index if not exists idx_live_map_manual_static_map_category on live_map_manual_static_points(map_id, category);
create index if not exists idx_live_map_manual_static_floor_id on live_map_manual_static_points(floor_id);
create index if not exists idx_live_map_manual_static_is_use on live_map_manual_static_points(is_use);
create index if not exists idx_live_map_manual_static_map_sort on live_map_manual_static_points(map_id, floor_id, category, sort_order, name_en);

-- Service reads keep the same point ID and prefer the manually placed point.
create or replace view live_map_static_points_effective as
select id, map_id, floor_id, category, name_en, name_ko, name_ja, description_en, description_ko, description_ja, image, x, z, metadata, is_use, sort_order, update_time
from live_map_manual_static_points
union all
select id, map_id, floor_id, category, name_en, name_ko, name_ja, description_en, description_ko, description_ja, image, x, z, metadata, is_use, sort_order, update_time
from live_map_static_points a
where not exists (select 1 from live_map_manual_static_points m where m.id = a.id);

COMMIT;
