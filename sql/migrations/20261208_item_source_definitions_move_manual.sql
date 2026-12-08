BEGIN;

-- Run after the API and Airflow readers have switched to item_definitions_effective.
LOCK TABLE items, item_manual_definitions IN SHARE ROW EXCLUSIVE MODE;

CREATE TEMP TABLE manual_item_ids (id text PRIMARY KEY) ON COMMIT DROP;
INSERT INTO manual_item_ids VALUES
    ('item_010'), ('item_011'), ('item_018'), ('item_019'),
    ('item_020'), ('item_021'), ('item_022');

DO $$
DECLARE
    missing text;
BEGIN
    SELECT string_agg(ids.id, ', ' ORDER BY ids.id) INTO missing
    FROM manual_item_ids ids
    WHERE NOT EXISTS (SELECT 1 FROM item_definitions_effective i WHERE i.id = ids.id);
    IF missing IS NOT NULL THEN
        RAISE EXCEPTION 'Manual item definitions are missing: %', missing;
    END IF;
END;
$$;

INSERT INTO item_manual_definitions (id, parent_category, category, name_en, name_ko, name_ja, normalized_name, weight, width, height, image, update_time)
SELECT a.id, a.parent_category, a.category, a.name_en, a.name_ko, a.name_ja, a.normalized_name, a.weight, a.width, a.height, a.image, a.update_time
FROM items a
JOIN manual_item_ids ids ON ids.id = a.id
ON CONFLICT (id) DO NOTHING;

DELETE FROM items a
USING manual_item_ids ids
WHERE a.id = ids.id
  AND EXISTS (SELECT 1 FROM item_manual_definitions m WHERE m.id = a.id);

COMMIT;
