-- 파티 방 한 줄 설명, 공개방(비밀번호 없는 방), 모집 채팅에 방 올리기.
-- 기존 방은 모두 비공개방으로 그대로 남는다.
BEGIN;

alter table live_map_party_rooms add column if not exists description varchar(80);
alter table live_map_party_rooms alter column password_hash drop not null;
alter table live_map_party_rooms add column if not exists posted_at timestamptz;
alter table live_map_party_rooms add column if not exists first_posted_at timestamptz;

COMMIT;
