BEGIN;

LOCK TABLE public.items IN SHARE ROW EXCLUSIVE MODE;

create table if not exists item_identities (
    id text primary key
);

INSERT INTO item_identities (id) SELECT id FROM items;

-- Preserve existing referential actions, deferral and validation settings.
DO $$
DECLARE
    fk record;
BEGIN
    FOR fk IN
        SELECT conrelid::regclass AS child, conname, pg_get_constraintdef(oid) AS definition
        FROM pg_constraint
        WHERE contype = 'f' AND confrelid = 'public.items'::regclass
          AND conparentid = 0
        ORDER BY conrelid, conname
    LOOP
        EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', fk.child, fk.conname);
        EXECUTE format(
            'ALTER TABLE %s ADD CONSTRAINT %I %s',
            fk.child, fk.conname,
            regexp_replace(fk.definition, 'REFERENCES (public\.)?items\(', 'REFERENCES public.item_identities(')
        );
    END LOOP;
END;
$$;

ALTER TABLE items ADD CONSTRAINT items_id_fkey FOREIGN KEY (id) REFERENCES item_identities(id);

create table if not exists item_manual_definitions (
    id text primary key references item_identities(id),
    parent_category text,
    category text,
    name_en text,
    name_ko text,
    name_ja text,
    normalized_name text,
    weight numeric,
    width integer,
    height integer,
    image text,
    update_time timestamptz default now()
);
create index if not exists idx_item_manual_definitions_normalized_name
    on item_manual_definitions(normalized_name);

-- Register either source before enforcing the common identity foreign key.
create or replace function register_item_identity() returns trigger
language plpgsql as $$
begin
    insert into item_identities (id) values (new.id) on conflict do nothing;
    perform 1 from item_identities where id = new.id for update;
    if tg_table_name = 'items'
       and exists (select 1 from item_manual_definitions where id = new.id) then
        return null;
    end if;
    return new;
end;
$$;

create or replace function remove_unused_item_identity() returns trigger
language plpgsql as $$
begin
    perform 1 from item_identities where id = old.id for update;
    delete from item_identities
    where id = old.id
      and not exists (select 1 from items where id = old.id)
      and not exists (select 1 from item_manual_definitions where id = old.id);
    return old;
end;
$$;

create trigger register_automatic_item_identity before insert on items
    for each row execute function register_item_identity();
create trigger register_manual_item_identity before insert on item_manual_definitions
    for each row execute function register_item_identity();
create trigger remove_unused_automatic_item_identity after delete on items
    for each row execute function remove_unused_item_identity();
create trigger remove_unused_manual_item_identity after delete on item_manual_definitions
    for each row execute function remove_unused_item_identity();

create or replace view item_definitions_effective as
select id, parent_category, category, name_en, name_ko, name_ja, normalized_name, weight, width, height, image, update_time
from item_manual_definitions
union all
select id, parent_category, category, name_en, name_ko, name_ja, normalized_name, weight, width, height, image, update_time
from items a
where not exists (select 1 from item_manual_definitions m where m.id = a.id);

COMMIT;
