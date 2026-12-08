BEGIN;

create table if not exists item_manual_details (
    item_id text primary key references items(id) on delete cascade,
    memo_ko text,
    memo_en text,
    memo_ja text
);

-- 기존 백엔드의 배포 전 호환을 위해 items의 메모 컬럼은 유지한다.
INSERT INTO item_manual_details (item_id, memo_ko, memo_en, memo_ja)
SELECT id, memo_ko, memo_en, memo_ja
FROM items
WHERE memo_ko IS NOT NULL OR memo_en IS NOT NULL OR memo_ja IS NOT NULL
ON CONFLICT (item_id) DO NOTHING;

COMMIT;
