BEGIN;

ALTER TABLE achievement_manual
    ADD COLUMN IF NOT EXISTS anchor_slug text;

UPDATE achievement_manual AS m
SET anchor_slug = anchors.anchor_slug
FROM (VALUES
    ('68e8f02ff3a1196d1a05f2cb', 'survivor-story'),
    ('65141f80a3dd9b6aa7159ef0', 'survivor-pmc')
) AS anchors(id, anchor_slug)
WHERE m.id = anchors.id
  AND m.anchor_slug IS NULL;

COMMIT;
