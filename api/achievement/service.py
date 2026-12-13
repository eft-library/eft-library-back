from sqlalchemy import text

from database import Database


LIST_ACHIEVEMENTS = text("""
    SELECT a.id,
           a.normalized_name,
           COALESCE(m.anchor_slug, a.normalized_name) AS anchor_slug,
           a.name_en, a.name_ko, a.name_ja,
           COALESCE(m.description_en, a.description_en) AS description_en,
           COALESCE(m.description_ko, a.description_ko) AS description_ko,
           COALESCE(m.description_ja, a.description_ja) AS description_ja,
           COALESCE(m.hidden, a.hidden) AS hidden,
           a.side,
           a.normalized_side,
           COALESCE(m.rarity, a.rarity) AS rarity,
           COALESCE(m.rarity, a.normalized_rarity) AS normalized_rarity,
           a.players_completed_percent,
           a.adjusted_players_completed_percent,
           a.image_link,
           m.topic,
           COALESCE(m.notes_en, '[]'::jsonb) AS notes_en,
           COALESCE(m.notes_ko, '[]'::jsonb) AS notes_ko,
           COALESCE(m.notes_ja, '[]'::jsonb) AS notes_ja,
           COALESCE(m.rewards_en, '[]'::jsonb) AS rewards_en,
           COALESCE(m.rewards_ko, '[]'::jsonb) AS rewards_ko,
           COALESCE(m.rewards_ja, '[]'::jsonb) AS rewards_ja,
           m.event_en, m.event_ko, m.event_ja,
           m.event_quest,
           m.event_quest_link,
           COALESCE(m.links, '[]'::jsonb) AS links,
           m.sort_order,
           GREATEST(a.update_time, m.update_time) AS update_time
    FROM achievements AS a
    LEFT JOIN achievement_manual AS m ON m.id = a.id
    ORDER BY array_position(
        ARRAY['boss', 'combat', 'survive', 'story', 'quest', 'prestige',
              'season', 'event', 'retired'], m.topic
    ) NULLS LAST, m.sort_order NULLS LAST, a.name_en NULLS LAST, a.id
""")


def get_achievements():
    with Database.SessionLocal() as session:
        return [dict(row) for row in session.execute(LIST_ACHIEVEMENTS).mappings()]
