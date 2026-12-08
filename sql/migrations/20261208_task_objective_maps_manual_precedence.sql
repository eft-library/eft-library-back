begin;

-- 수동 맵이 등록된 목표는 수동 맵 목록 전체를 사용한다.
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
    )
) base;

commit;
