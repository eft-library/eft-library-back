begin;

-- 퀘스트 페이지의 '이벤트' 칸에 모아 보여 줄 퀘스트. 기획자가 직접 관리한다.
-- 퀘스트의 상인(trader_id)은 바꾸지 않으므로 원래 상인 목록에도 그대로 나온다.
-- 행이 없으면 이벤트 칸 자체가 나오지 않는다.
create table if not exists task_manual_event_quests (
    task_id text primary key,
    sort_order integer,
    is_use boolean not null default true,
    update_time timestamptz not null default now()
);

commit;
