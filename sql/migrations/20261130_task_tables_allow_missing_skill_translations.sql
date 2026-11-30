begin;

-- 번역이 없는 보상도 복사하고, 재실행 시 동일한 행을 중복 삽입하지 않는다.

alter table task_finish_reward_skills
    drop constraint if exists task_finish_reward_skills_pkey,
    alter column task_id set not null,
    alter column name_en set not null,
    alter column name_ko drop not null,
    alter column name_ja drop not null,
    drop constraint if exists task_finish_reward_skills_identity_key,
    add constraint task_finish_reward_skills_identity_key
        unique nulls not distinct (task_id, name_en, name_ko, name_ja);

alter table task_manual_finish_reward_skills
    drop constraint if exists task_manual_finish_reward_skills_pkey,
    alter column task_id set not null,
    alter column name_en set not null,
    alter column name_ko drop not null,
    alter column name_ja drop not null,
    drop constraint if exists task_manual_finish_reward_skills_identity_key,
    add constraint task_manual_finish_reward_skills_identity_key
        unique nulls not distinct (task_id, name_en, name_ko, name_ja);

commit;
