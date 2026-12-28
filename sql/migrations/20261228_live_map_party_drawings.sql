BEGIN;

create table if not exists live_map_party_drawings
(
    draw_order integer generated always as identity primary key,
    id uuid not null,
    room_id uuid not null references live_map_party_rooms(id) on delete cascade,
    created_by_member_id uuid not null,
    map_id text not null references maps(id) on delete restrict,
    floor_id text not null references live_map_floors(id) on delete cascade,
    layer_id varchar(64),
    color varchar(7) not null,
    erase boolean not null,
    points json not null check (json_array_length(points) between 1 and 20000),
    width double precision not null check (width > 0 and width <= 48),
    zoom double precision not null check (zoom between -2 and 4),
    unique (room_id, id),
    foreign key (room_id, created_by_member_id)
        references live_map_party_members(room_id, id) on delete cascade
);
create index if not exists idx_live_map_party_drawings_order
    on live_map_party_drawings(room_id, draw_order);
create index if not exists idx_live_map_party_drawings_member
    on live_map_party_drawings(room_id, created_by_member_id);

COMMIT;
