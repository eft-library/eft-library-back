BEGIN;

ALTER TABLE task_manual_objective_overrides
    ADD COLUMN IF NOT EXISTS sort_order integer;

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
       coalesce(o.sort_order, base.sort_order) as sort_order,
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

COMMIT;
