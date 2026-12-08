-- task 전환 전에 사용한 조회로, 기존 quests 계열이 있는 DB에서만 실행한다.
-- 퀘스트 분리 미리보기. 모든 결과는 같은 읽기 전용 스냅샷을 사용한다.
-- 접두사는 수동 등록 후보를 찾는 기준이다. 별도 ID는 이 결과와 대조한다.
begin transaction isolation level repeatable read read only;

-- 1. 퀘스트별 수동 등록 후보와 기획자 편집 후보.
-- 이름은 자동 수집과 수동 편집을 현재 행만으로 구별할 수 없다.
select id as quest_id, normalized_name, name_en, name_ko, name_ja,
       id ~ '^(seasons1|temporary|rework)-' as manual_quest_candidate,
       guide_en, guide_ko, guide_ja, affinity_type, is_use, sort_order
from quests
where id ~ '^(seasons1|temporary|rework)-'
   or nullif(btrim(guide_en), '') is not null
   or nullif(btrim(guide_ko), '') is not null
   or nullif(btrim(guide_ja), '') is not null
   or affinity_type is not null or not is_use or sort_order is not null
order by manual_quest_candidate desc, id;

-- 2. 목표별 후보. 자동 퀘스트에 붙은 수동 목표도 따로 확인한다.
-- 한·일 설명의 존재 여부만으로 번역의 입력 주체를 판정하지 않는다.
select quest_id, objective_id,
       quest_id ~ '^(seasons1|temporary|rework)-' as manual_quest_candidate,
       objective_id ~ '^(seasons1|temporary|rework)-' as manual_objective_candidate,
       description_en, description_ko, description_ja, is_use,
       count(*) over (partition by objective_id) as objective_id_owner_count
from quest_objectives
order by manual_quest_candidate desc, manual_objective_candidate desc,
         quest_id, objective_id;

-- 3. 접두사 기준으로 수동 후보 한쪽과 다른 출처 후보 한쪽을 잇는 관계.
select r.quest_id, r.related_quest_id, r.relation_type, r.sort_order,
       q.id is null or related.id is null as missing_quest
from quest_relations r
left join quests q on q.id = r.quest_id
left join quests related on related.id = r.related_quest_id
where (r.quest_id ~ '^(seasons1|temporary|rework)-')
   <> (r.related_quest_id ~ '^(seasons1|temporary|rework)-')
order by r.quest_id, r.related_quest_id, r.relation_type;

-- 4. 수동 퀘스트 후보의 하위 9개 테이블 건수.
-- 자동 퀘스트는 수동 목표 후보의 연결만 집계하며 관계·보상 건수는 NULL이다.
-- 관계는 양 끝 중 하나라도 해당 퀘스트면 집계한다. 0건은 현재 상태다.
with review_quests as (
    select id as quest_id, true as manual_quest_candidate
    from quests
    where id ~ '^(seasons1|temporary|rework)-'
    union all
    select distinct quest_id, false
    from quest_objectives
    where objective_id ~ '^(seasons1|temporary|rework)-'
      and quest_id !~ '^(seasons1|temporary|rework)-'
)
select q.quest_id, q.manual_quest_candidate,
       (select count(*) from quest_objectives o
        where o.quest_id = q.quest_id
          and (q.manual_quest_candidate
               or o.objective_id ~ '^(seasons1|temporary|rework)-')) as objective_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_relations r
            where q.quest_id in (r.quest_id, r.related_quest_id))
       end as relation_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_finish_reward_items r where r.quest_id = q.quest_id)
       end as reward_items_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_finish_reward_skills r where r.quest_id = q.quest_id)
       end as reward_skills_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_finish_reward_trader_standing r where r.quest_id = q.quest_id)
       end as reward_trader_standing_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_finish_reward_offer_unlock r where r.quest_id = q.quest_id)
       end as reward_offer_unlock_count,
       case when q.manual_quest_candidate then
           (select count(*) from quest_finish_reward_craft_unlocks r where r.quest_id = q.quest_id)
       end as reward_craft_unlocks_count,
       (select count(*) from quest_objective_items c
        join quest_objectives o on o.objective_id = c.objective_id
        where o.quest_id = q.quest_id
          and (q.manual_quest_candidate
               or o.objective_id ~ '^(seasons1|temporary|rework)-')) as objective_items_count,
       (select count(*) from quest_objective_maps c
        join quest_objectives o on o.objective_id = c.objective_id
        where o.quest_id = q.quest_id
          and (q.manual_quest_candidate
               or o.objective_id ~ '^(seasons1|temporary|rework)-')) as objective_maps_count,
       (select count(*) from quest_objective_required_keys c
        join quest_objectives o on o.objective_id = c.objective_id
        where o.quest_id = q.quest_id
          and (q.manual_quest_candidate
               or o.objective_id ~ '^(seasons1|temporary|rework)-')) as objective_required_keys_count
from review_quests q
order by q.manual_quest_candidate desc, q.quest_id;

commit;
