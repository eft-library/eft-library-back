begin;

alter table task_manual_objective_required_keys
    add column if not exists is_use boolean not null default true;

create or replace view task_objective_required_keys_effective as
select task_id as quest_id,
       objective_id,
       key_id
from (
    select m.task_id, m.objective_id, m.key_id
    from task_manual_objective_required_keys m
    where m.is_use
    union all
    select a.task_id, a.objective_id, a.key_id
    from task_objective_required_keys a
    where not exists (
        select 1 from task_manual_objective_required_keys m
        where m.task_id = a.task_id
          and m.objective_id = a.objective_id
          and m.key_id = a.key_id
    )
) base;

commit;
