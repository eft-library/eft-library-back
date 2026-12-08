BEGIN;

-- 운영 적용 전 백업과 일일·초기 DAG 전환을 확인한다.
-- 승인된 레거시 ID만 검사에서 제외한다. 보상·목표 연결은 키로 대조한다.
CREATE TEMP TABLE excluded_legacy_quests (quest_id text PRIMARY KEY) ON COMMIT DROP;
INSERT INTO excluded_legacy_quests VALUES
    ('625d6ff5ddc94657c21a1625'),
    ('625d6ffaf7308432be1d44c5'),
    ('625d6ffcaa168e51321d69d7'),
    ('625d6fff4149f1149b5b12c9'),
    ('625d7001c4874104f230c0c5'),
    ('625d70031ed3bb5bcc5bd9e5'),
    ('625d7005a4eb80027c4f2e09'),
    ('625d700cc48e6c62a440fab5');

CREATE TEMP TABLE excluded_legacy_objectives (
    quest_id text,
    objective_id text,
    PRIMARY KEY (quest_id, objective_id)
) ON COMMIT DROP;
INSERT INTO excluded_legacy_objectives VALUES
    ('625d6ff5ddc94657c21a1625', '625eb7fe1ed3bb5bcc5bd9e6'),
    ('625d6ff5ddc94657c21a1625', '625eb80da4eb80027c4f2e0a'),
    ('625d6ff5ddc94657c21a1625', '625eb81df7308432be1d44c6'),
    ('625d6ff5ddc94657c21a1625', '625eb82ac4874104f230c0c6'),
    ('625d6ffaf7308432be1d44c5', '625ecedaa4eb80027c4f2e0b'),
    ('625d6ffaf7308432be1d44c5', '625ecee6f7308432be1d44c7'),
    ('625d6ffaf7308432be1d44c5', '625eceebc4874104f230c0c7'),
    ('625d6ffaf7308432be1d44c5', '6386410704a59f742a7a3b45'),
    ('625d6ffcaa168e51321d69d7', '625ed292c4874104f230c0c8'),
    ('625d6fff4149f1149b5b12c9', '62602852c48e6c62a440fab6'),
    ('625d6fff4149f1149b5b12c9', '62602858efebc4442a7b3876'),
    ('625d6fff4149f1149b5b12c9', '6260285c1ed3bb5bcc5bd9e8'),
    ('625d6fff4149f1149b5b12c9', '638643e03674202b7d07c9e5'),
    ('625d7001c4874104f230c0c5', '6260295faa168e51321d69d9'),
    ('625d7001c4874104f230c0c5', '62602a37c4874104f230c0ca'),
    ('625d7001c4874104f230c0c5', '62602a44e7578c305945c9c5'),
    ('625d7001c4874104f230c0c5', '62602aaff7308432be1d44c9'),
    ('625d70031ed3bb5bcc5bd9e5', '62602b061ed3bb5bcc5bd9ea'),
    ('625d70031ed3bb5bcc5bd9e5', '62602b0ea4eb80027c4f2e0e'),
    ('625d70031ed3bb5bcc5bd9e5', '62602b17f7308432be1d44ca'),
    ('625d70031ed3bb5bcc5bd9e5', '62602b1ec4874104f230c0cb'),
    ('625d70031ed3bb5bcc5bd9e5', '62602b26e7578c305945c9c6'),
    ('625d70031ed3bb5bcc5bd9e5', '633d8b5dbc99da1cf0685f36'),
    ('625d70031ed3bb5bcc5bd9e5', '633d8b77f2ab4f3f095029d6'),
    ('625d7005a4eb80027c4f2e09', '62602c89a4eb80027c4f2e0f'),
    ('625d7005a4eb80027c4f2e09', '63ab617b87413d64ae0ac210'),
    ('625d700cc48e6c62a440fab5', '6391e2f9e705511c8a4a1b85'),
    ('625d700cc48e6c62a440fab5', '6391e31bfa894f0a866afdec'),
    ('625d700cc48e6c62a440fab5', '6391e329c115f907b14700b1'),
    ('625d700cc48e6c62a440fab5', '63ab727b1287ef0b827d0c95'),
    ('67a0966817e34930e500754c', '67a0d8f2db972857cd90d9c0'),
    ('67a0966817e34930e500754c', '67e41d4e9f783e8f4b234a1b'),
    ('rework-cast-the-net', 'rework-cast-the-net-1'),
    ('rework-cast-the-net', 'rework-cast-the-net-2'),
    ('rework-cast-the-net', 'rework-cast-the-net-3'),
    ('rework-cast-the-net', 'rework-cast-the-net-4'),
    ('rework-cast-the-net', 'rework-cast-the-net-5'),
    ('rework-cast-the-net', 'rework-cast-the-net-6'),
    ('rework-unanswered-calls', 'rework-unanswered-calls-1'),
    ('rework-uninvited-guests-part-1', 'rework-uninvited-guests-part-1-1'),
    ('rework-uninvited-guests-part-1', 'rework-uninvited-guests-part-1-2'),
    ('rework-uninvited-guests-part-1', 'rework-uninvited-guests-part-1-3'),
    ('rework-uninvited-guests-part-1', 'rework-uninvited-guests-part-1-4'),
    ('rework-uninvited-guests-part-1', 'rework-uninvited-guests-part-1-5'),
    ('rework-uninvited-guests-part-2', 'rework-uninvited-guests-part-2-1'),
    ('seasons1-1', 'seasons1-1-1'),
    ('seasons1-1', 'seasons1-1-2'),
    ('seasons1-1', 'seasons1-1-3'),
    ('seasons1-1', 'seasons1-1-4'),
    ('seasons1-1', 'seasons1-1-5'),
    ('seasons1-1', 'seasons1-1-6'),
    ('seasons1-1', 'seasons1-1-7'),
    ('seasons1-1', 'seasons1-1-8'),
    ('seasons1-2', 'seasons1-2-1'),
    ('seasons1-2', 'seasons1-2-2'),
    ('seasons1-3', 'seasons1-3-1');

-- 삭제 직전 레거시 쓰기를 막고 같은 스냅샷에서 누락을 확인한다.
LOCK TABLE
    quest_relations,
    quest_finish_reward_skills,
    quest_finish_reward_trader_standing,
    quest_finish_reward_offer_unlock,
    quest_finish_reward_items,
    quest_finish_reward_craft_unlocks,
    quest_objective_items,
    quest_objective_maps,
    quest_objective_required_keys,
    quest_objectives,
    quests,
    quest_reward_customizations
IN ACCESS EXCLUSIVE MODE;

DO $$
DECLARE
    missing text;
BEGIN
    SELECT string_agg(source_table || '=' || missing_count, ', ' ORDER BY source_table)
      INTO missing
    FROM (
    SELECT 'quests' AS source_table, count(*) AS missing_count
    FROM quests q
    WHERE NOT EXISTS (SELECT 1 FROM task_definitions_effective t WHERE t.id = q.id)
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = q.id)
    UNION ALL
    SELECT 'quest_objectives' AS source_table, count(*) AS missing_count
    FROM quest_objectives o
    WHERE NOT EXISTS (SELECT 1 FROM task_objectives_effective t WHERE (t.quest_id, t.objective_id) = (o.quest_id, o.objective_id))
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_objectives e WHERE (e.quest_id, e.objective_id) = (o.quest_id, o.objective_id))
    UNION ALL
    SELECT 'quest_reward_customizations' AS source_table, count(*) AS missing_count
    FROM quest_reward_customizations r
    WHERE NOT EXISTS (SELECT 1 FROM task_definitions_effective t WHERE t.id = r.quest_id)
    UNION ALL
    SELECT 'quest_relations' AS source_table, count(*) AS missing_count
    FROM quest_relations r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_relations_effective t
            WHERE t.quest_id = r.quest_id
              AND t.related_quest_id = r.related_quest_id
              AND t.relation_type = r.relation_type
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id IN (r.quest_id, r.related_quest_id))
    UNION ALL
    -- 영어 스킬명과 상승량이 같으면 번역 차이를 허용한다.
    SELECT 'quest_finish_reward_skills' AS source_table, count(*) AS missing_count
    FROM quest_finish_reward_skills r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_finish_reward_skills_effective t
            WHERE t.quest_id = r.quest_id
              AND t.name_en = r.name_en
              AND t.skill_level IS NOT DISTINCT FROM r.skill_level
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = r.quest_id)
    UNION ALL
    SELECT 'quest_finish_reward_trader_standing' AS source_table, count(*) AS missing_count
    FROM quest_finish_reward_trader_standing r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_finish_reward_trader_standing_effective t
            WHERE t.quest_id = r.quest_id
              AND t.trader_id = r.trader_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = r.quest_id)
    UNION ALL
    SELECT 'quest_finish_reward_offer_unlock' AS source_table, count(*) AS missing_count
    FROM quest_finish_reward_offer_unlock r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_finish_reward_offer_unlock_effective t
            WHERE t.quest_id = r.quest_id
              AND t.offer_id = r.offer_id
              AND t.item_id = r.item_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = r.quest_id)
    UNION ALL
    SELECT 'quest_finish_reward_items' AS source_table, count(*) AS missing_count
    FROM quest_finish_reward_items r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_finish_reward_items_effective t
            WHERE t.quest_id = r.quest_id
              AND t.item_id = r.item_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = r.quest_id)
    UNION ALL
    SELECT 'quest_finish_reward_craft_unlocks' AS source_table, count(*) AS missing_count
    FROM quest_finish_reward_craft_unlocks r
    WHERE NOT EXISTS (
            SELECT 1 FROM task_finish_reward_craft_unlocks_effective t
            WHERE t.quest_id = r.quest_id
              AND t.craft_id = r.craft_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_quests e WHERE e.quest_id = r.quest_id)
    UNION ALL
    SELECT 'quest_objective_items' AS source_table, count(*) AS missing_count
    FROM quest_objective_items r
    LEFT JOIN quest_objectives o ON o.objective_id = r.objective_id
    WHERE NOT EXISTS (
            SELECT 1 FROM task_objective_items_effective t
            WHERE t.quest_id = o.quest_id
              AND t.objective_id = r.objective_id
              AND t.item_id = r.item_id
              AND t.item_type = r.item_type
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_objectives e WHERE (e.quest_id, e.objective_id) = (o.quest_id, o.objective_id))
    UNION ALL
    SELECT 'quest_objective_maps' AS source_table, count(*) AS missing_count
    FROM quest_objective_maps r
    LEFT JOIN quest_objectives o ON o.objective_id = r.objective_id
    WHERE NOT EXISTS (
            SELECT 1 FROM task_objective_maps_effective t
            WHERE t.quest_id = o.quest_id
              AND t.objective_id = r.objective_id
              AND t.map_id = r.map_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_objectives e WHERE (e.quest_id, e.objective_id) = (o.quest_id, o.objective_id))
        -- 운영에서 수동 맵으로 대체한 기존 맵 3건.
        AND NOT EXISTS (
            SELECT 1
            FROM (VALUES
                ('5b478eca86f7744642012254', '5b478f6886f774464201225a', '5704e554d2720bac5b8b456e'),
                ('675c1cf4a757ddd00404f0a3', '675c1cf4a757ddd00404f0a6', '6733700029c367a3d40b02af'),
                ('67a0970744893b9f3f0d9b68', '67dbe0f532ff08bfa13237a8', '6733700029c367a3d40b02af')
            ) AS replaced(quest_id, objective_id, map_id)
            JOIN task_manual_objective_maps m
              ON (m.task_id, m.objective_id) = (replaced.quest_id, replaced.objective_id)
            WHERE (replaced.quest_id, replaced.objective_id, replaced.map_id)
                = (o.quest_id, r.objective_id, r.map_id)
        )
    UNION ALL
    SELECT 'quest_objective_required_keys' AS source_table, count(*) AS missing_count
    FROM quest_objective_required_keys r
    LEFT JOIN quest_objectives o ON o.objective_id = r.objective_id
    WHERE NOT EXISTS (
            SELECT 1 FROM task_objective_required_keys_effective t
            WHERE t.quest_id = o.quest_id
              AND t.objective_id = r.objective_id
              AND t.key_id = r.key_id
        )
        AND NOT EXISTS (SELECT 1 FROM excluded_legacy_objectives e WHERE (e.quest_id, e.objective_id) = (o.quest_id, o.objective_id))
    ) checks
    WHERE missing_count > 0;

    IF missing IS NOT NULL THEN
        RAISE EXCEPTION 'Unreviewed legacy task rows missing from the new structure: %', missing;
    END IF;
END $$;

-- 운영에만 존재하는 이미지 작업 뷰의 출력과 권한을 유지한다.
DO $$
BEGIN
    IF to_regclass('public.vw_image_work') IS NOT NULL THEN
        CREATE OR REPLACE VIEW public.vw_image_work AS
        SELECT p.map_id,
               q.name_ko AS quest_name,
               d.description_ko,
               d.point_id,
               d.id AS detail_id,
               d.sort_order,
               d.image
        FROM public.live_map_point_details AS d
        JOIN public.live_map_points AS p ON p.id = d.point_id
        JOIN public.task_definitions_effective AS q ON q.id = p.quest_id
        ORDER BY p.map_id, q.name_ko, d.description_ko, d.sort_order;
    END IF;
END $$;

ALTER TABLE quest_reward_customizations
    DROP CONSTRAINT fk_quest_reward_customizations_quest;

DROP TABLE
    quest_relations,
    quest_finish_reward_skills,
    quest_finish_reward_trader_standing,
    quest_finish_reward_offer_unlock,
    quest_finish_reward_items,
    quest_finish_reward_craft_unlocks,
    quest_objective_items,
    quest_objective_maps,
    quest_objective_required_keys,
    quest_objectives,
    quests
RESTRICT;

COMMIT;
