class QuestQuery:
    @staticmethod
    def completion_graph_sql():
        return """
            select q.id,
                   coalesce(require_rel.task_requirements, array[]::text[]) as task_requirements,
                   coalesce(next_rel.task_next, array[]::text[]) as task_next
            from task_definitions_effective q
                     left join lateral (
                         select array_agg(qr.related_quest_id order by qr.sort_order, qr.related_quest_id) as task_requirements
                         from task_relations_effective qr
                                  join task_definitions_effective related_q
                                       on related_q.id = qr.related_quest_id
                                      and related_q.is_use is true
                         where qr.quest_id = q.id
                           and qr.relation_type = 'require'
                     ) require_rel on true
                     left join lateral (
                         select array_agg(qr.related_quest_id order by qr.sort_order, qr.related_quest_id) as task_next
                         from task_relations_effective qr
                                  join task_definitions_effective related_q
                                       on related_q.id = qr.related_quest_id
                                      and related_q.is_use is true
                         where qr.quest_id = q.id
                           and qr.relation_type = 'next'
                     ) next_rel on true
            where q.is_use is true
            order by q.sort_order, q.id;
        """

    @staticmethod
    def quest_list_sql():
        return """
            select q.id,
                   q.normalized_name,
                   q.name_en,
                   q.name_ko,
                   q.name_ja,
                   q.trader_id,
                   q.kappa_required,
                   q.min_player_level,
                   q.affinity_type,
                   t.name_en as trader_name_en,
                   t.name_ko as trader_name_ko,
                   t.name_ja as trader_name_ja,
                   t.image as trader_image
            from task_definitions_effective q
                     left join traders t on q.trader_id = t.id
            where q.is_use is true
            order by q.sort_order, q.name_en;
        """

    @staticmethod
    def quest_feed_sql():
        return """
            select q.id,
                   q.normalized_name,
                   q.name_en,
                   q.name_ko,
                   q.name_ja,
                   q.guide_en,
                   q.guide_ko,
                   q.guide_ja,
                   q.affinity_type,
                   q.update_time
            from task_definitions_effective q
            where q.is_use is true
            order by q.sort_order, q.name_en;
        """

    @staticmethod
    def _quest_detail_select():
        return """
            select q.id,
                   q.normalized_name,
                   q.name_en,
                   q.name_ko,
                   q.name_ja,
                   q.trader_id,
                   q.experience,
                   q.delay_max,
                   q.delay_min,
                   q.kappa_required,
                   q.min_player_level,
                   q.affinity_type,
                   q.wiki_url,
                   q.guide_en,
                   q.guide_ko,
                   q.guide_ja,
                   t.name_en as trader_name_en,
                   t.name_ko as trader_name_ko,
                   t.name_ja as trader_name_ja,
                   t.normalized_name as trader_normalized_name,
                   t.image as trader_image
            from task_definitions_effective q
                     left join traders t on q.trader_id = t.id
        """

    @staticmethod
    def quest_detail_sql():
        return f"""
            {QuestQuery._quest_detail_select()}
            where q.normalized_name = :normalized_name
              and q.is_use is true;
        """

    @staticmethod
    def quest_details_by_name_sql():
        return f"""
            select detail.*
            from unnest(cast(:normalized_names as text[])) as names(normalized_name)
            cross join lateral (
                {QuestQuery._quest_detail_select()}
                where q.normalized_name = names.normalized_name
                  and q.is_use is true
                limit 1
            ) detail;
        """

    @staticmethod
    def trader_list_sql():
        return """
            select id,
                   name_en,
                   name_ko,
                   name_ja,
                   normalized_name,
                   image
            from traders
            where is_use is true
            order by sort_order, name_en;
        """

    @staticmethod
    def quest_list_by_trader_sql():
        return """
            select q.id, q.normalized_name
            from task_definitions_effective q
                     join traders t on q.trader_id = t.id
            where t.normalized_name = :trader_normalized_name
              and q.is_use is true
            order by q.sort_order, q.name_en;
        """

    @staticmethod
    def event_quest_list_sql():
        return """
            select q.id, q.normalized_name
            from task_manual_event_quests e
                     join task_definitions_effective q on q.id = e.task_id
            where e.is_use is true
              and q.is_use is true
            order by e.sort_order, q.sort_order, q.name_en;
        """

    @staticmethod
    def quest_list_by_trader_id_sql():
        return """
            select q.id,
                   q.normalized_name,
                   q.name_en,
                   q.name_ko,
                   q.name_ja,
                   q.kappa_required,
                   q.min_player_level,
                   q.affinity_type
            from task_definitions_effective q
            where q.trader_id = :trader_id
              and q.is_use is true
            order by q.sort_order, q.name_en;
        """

    @staticmethod
    def quest_relations_sql():
        return """
            select qr.quest_id,
                   qr.relation_type,
                   qr.sort_order,
                   rq.id as related_quest_id,
                   rq.normalized_name,
                   rq.name_en,
                   rq.name_ko,
                   rq.name_ja,
                   rq.affinity_type
            from task_relations_effective qr
                     join task_definitions_effective rq on qr.related_quest_id = rq.id
            where qr.quest_id = any(:quest_ids)
              and rq.is_use is true
            order by qr.relation_type, qr.sort_order, rq.name_en;
        """

    @staticmethod
    def quest_objectives_sql():
        return """
            select objective_id,
                   quest_id,
                   type,
                   description_en,
                   description_ko,
                   description_ja,
                   count,
                   found_in_raid,
                   optional,
                   sort_order
            from task_objectives_effective
            where quest_id = any(:quest_ids)
              and is_use is true
            order by sort_order, objective_id;
        """

    @staticmethod
    def quest_objective_live_map_points_sql():
        return """
            select distinct on (p.quest_id, p.objective_id)
                   p.quest_id,
                   p.objective_id,
                   p.id as point_id,
                   m.normalized_name as map,
                   count(*) over (partition by p.quest_id, p.objective_id) as point_count
            from live_map_points p
            join maps m on m.id = p.map_id
            where p.quest_id = any(:quest_ids)
              and p.objective_id is not null
              and nullif(btrim(m.normalized_name), '') is not null
            order by p.quest_id, p.objective_id, p.id;
        """

    @staticmethod
    def quest_objective_items_sql():
        return """
            select qoi.quest_id,
                   qoi.objective_id,
                   qoi.item_type,
                   qoi.sort_order,
                   i.id as item_id,
                   i.normalized_name,
                   i.name_en,
                   i.name_ko,
                   i.name_ja,
                   i.image
            from task_objective_items_effective qoi
                     left join item_definitions_effective i on qoi.item_id = i.id
            where qoi.quest_id = any(:quest_ids)
              and (qoi.quest_id, qoi.objective_id) in (
                select quest_id, objective_id
                from task_objectives_effective
                where quest_id = any(:quest_ids)
                  and is_use is true
            )
            order by qoi.objective_id, qoi.sort_order, i.name_en;
        """

    @staticmethod
    def quest_objective_required_keys_sql():
        return """
            select qork.quest_id,
                   qork.objective_id,
                   i.id as key_id,
                   i.normalized_name,
                   i.name_en,
                   i.name_ko,
                   i.name_ja,
                   i.image
            from task_objective_required_keys_effective qork
                     left join item_definitions_effective i on qork.key_id = i.id
            where qork.quest_id = any(:quest_ids)
              and (qork.quest_id, qork.objective_id) in (
                select quest_id, objective_id
                from task_objectives_effective
                where quest_id = any(:quest_ids)
                  and is_use is true
            )
            order by qork.objective_id, i.name_en;
        """

    @staticmethod
    def quest_objective_maps_sql():
        return """
            select qom.quest_id,
                   qom.objective_id,
                   qom.sort_order,
                   m.id as map_id,
                   m.normalized_name,
                   m.name_en,
                   m.name_ko,
                   m.name_ja
            from task_objective_maps_effective qom
                     left join maps m on qom.map_id = m.id
            where qom.quest_id = any(:quest_ids)
              and (qom.quest_id, qom.objective_id) in (
                select quest_id, objective_id
                from task_objectives_effective
                where quest_id = any(:quest_ids)
                  and is_use is true
            )
            order by qom.objective_id, qom.sort_order, m.name_en;
        """

    @staticmethod
    def quest_reward_skills_sql():
        return """
            select quest_id,
                   name_en,
                   name_ko,
                   name_ja,
                   skill_level,
                   sort_order
            from task_finish_reward_skills_effective
            where quest_id = any(:quest_ids)
            order by sort_order, name_en;
        """

    @staticmethod
    def quest_reward_trader_standing_sql():
        return """
            select qfrts.quest_id,
                   qfrts.trader_id,
                   qfrts.standing,
                   qfrts.sort_order,
                   t.normalized_name,
                   t.name_en,
                   t.name_ko,
                   t.name_ja,
                   t.image
            from task_finish_reward_trader_standing_effective qfrts
                     left join traders t on qfrts.trader_id = t.id
            where qfrts.quest_id = any(:quest_ids)
            order by qfrts.sort_order, t.name_en;
        """

    @staticmethod
    def quest_reward_offer_unlock_sql():
        return """
            select qfrou.quest_id,
                   qfrou.offer_id,
                   qfrou.trader_id,
                   qfrou.item_id,
                   qfrou.level,
                   qfrou.sort_order,
                   t.normalized_name as trader_normalized_name,
                   t.name_en as trader_name_en,
                   t.name_ko as trader_name_ko,
                   t.name_ja as trader_name_ja,
                   t.image as trader_image,
                   i.normalized_name as item_normalized_name,
                   i.name_en as item_name_en,
                   i.name_ko as item_name_ko,
                   i.name_ja as item_name_ja,
                   i.image as item_image
            from task_finish_reward_offer_unlock_effective qfrou
                     left join traders t on qfrou.trader_id = t.id
                     left join item_definitions_effective i on qfrou.item_id = i.id
            where qfrou.quest_id = any(:quest_ids)
            order by qfrou.sort_order, qfrou.offer_id;
        """

    @staticmethod
    def quest_reward_items_sql():
        return """
            select qfri.quest_id,
                   qfri.item_id,
                   qfri.quantity,
                   qfri.sort_order,
                   i.normalized_name,
                   i.name_en,
                   i.name_ko,
                   i.name_ja,
                   i.image
            from task_finish_reward_items_effective qfri
                     left join item_definitions_effective i on qfri.item_id = i.id
            where qfri.quest_id = any(:quest_ids)
            order by qfri.sort_order, i.name_en;
        """

    @staticmethod
    def quest_reward_craft_unlocks_sql():
        return """
            select qfrcu.quest_id,
                   qfrcu.craft_id,
                   qfrcu.station_level,
                   qfrcu.sort_order,
                   hc.reward_item_id,
                   i.normalized_name,
                   i.name_en,
                   i.name_ko,
                   i.name_ja,
                   i.image,
                   hm.id as station_id,
                   hm.normalized_name as station_normalized_name,
                   hm.name_en as station_name_en,
                   hm.name_ko as station_name_ko,
                   hm.name_ja as station_name_ja
            from task_finish_reward_craft_unlocks_effective qfrcu
                     left join hideout_crafts hc on qfrcu.craft_id = hc.id
                     left join hideout_levels hl on hc.hideout_level_id = hl.id
                     left join hideout_master hm on hl.master_id = hm.id
                     left join item_definitions_effective i on hc.reward_item_id = i.id
            where qfrcu.quest_id = any(:quest_ids)
            order by qfrcu.sort_order, qfrcu.craft_id;
        """

    @staticmethod
    def quest_reward_customizations_sql():
        return """
            select qrc.quest_id,
                   qrc.reward_type,
                   qrc.customization_id,
                   qrc.sort_order,
                   c.name_key,
                   c.name_en,
                   c.name_ko,
                   c.name_ja,
                   c.image_link,
                   c.customization_type,
                   c.customization_type_name_key,
                   c.customization_type_name_en,
                   c.customization_type_name_ko,
                   c.customization_type_name_ja
            from task_manual_reward_customizations qrc
                     join customizations c on qrc.customization_id = c.id
            where qrc.quest_id = any(:quest_ids)
            order by qrc.reward_type, qrc.sort_order nulls last,
                     qrc.customization_id;
        """

    @staticmethod
    def quest_reward_customization_items_sql():
        return """
            select qrc.quest_id,
                   qrc.reward_type,
                   ci.customization_id,
                   ci.item_id,
                   ci.sort_order,
                   i.normalized_name,
                   i.name_en,
                   i.name_ko,
                   i.name_ja,
                   i.image
            from task_manual_reward_customizations qrc
                     join customization_items ci
                          on qrc.customization_id = ci.customization_id
                     left join item_definitions_effective i on ci.item_id = i.id
            where qrc.quest_id = any(:quest_ids)
            order by qrc.reward_type, ci.customization_id,
                     ci.sort_order nulls last, ci.item_id;
        """
