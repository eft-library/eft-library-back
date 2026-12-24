"""Move images embedded in lounge posts (data:image/...;base64) to the image server.

Prints what would change by default. Run from the repository root:

    python scripts/move_inline_images.py                      # check only
    python scripts/move_inline_images.py --apply              # upload and replace
    python scripts/move_inline_images.py --restore FILE       # put the original text back

--apply writes the original text of every changed post to a backup file first.
"""
import argparse
import gzip
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from sqlalchemy import text

from api.community.community_function import CommunityFunction
from api.community.inline_images import replace_images


def run(sessions, client=None, backup: Path | None = None, out=print) -> dict:
    """Without ``client`` nothing is uploaded or saved."""
    total = {"posts": 0, "images": 0, "failed": 0, "before": 0, "after": 0}
    with sessions() as session:
        ids = session.scalars(text(
            "SELECT id FROM community_posts WHERE contents LIKE '%data:image%' ORDER BY id")).all()
    for post_id in ids:
        with sessions.begin() as session:
            row = session.execute(text(
                "SELECT contents, thumbnail FROM community_posts WHERE id = :id FOR UPDATE"), {"id": post_id}).one()
            contents, moved, failed = replace_images(row.contents, client)
            total["failed"] += failed
            out(f"{post_id}: images={moved} failed={failed} {len(row.contents):,} -> {len(contents):,}")
            if not moved:
                continue
            total["posts"] += 1
            total["images"] += moved
            total["before"] += len(row.contents)
            total["after"] += len(contents)
            if client is None:
                continue
            with gzip.open(backup, "at", encoding="utf-8") as file:
                file.write(json.dumps({"id": post_id, "contents": row.contents, "thumbnail": row.thumbnail}) + "\n")
            session.execute(text(
                "UPDATE community_posts SET contents = :contents, thumbnail = :thumbnail WHERE id = :id"),
                {"id": post_id, "contents": contents,
                 "thumbnail": CommunityFunction.extract_thumbnail_img(contents) or row.thumbnail})
    out(json.dumps(total))
    return total


def restore(sessions, backup: Path, out=print) -> int:
    count = 0
    with gzip.open(backup, "rt", encoding="utf-8") as file, sessions.begin() as session:
        for line in file:
            session.execute(text(
                "UPDATE community_posts SET contents = :contents, thumbnail = :thumbnail WHERE id = :id"),
                json.loads(line))
            count += 1
    out(f"restored {count}")
    return count


def main():
    from database import Database
    from util.object_storage import create_object_storage_client

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true")
    action.add_argument("--restore", type=Path)
    options = parser.parse_args()
    if options.restore:
        restore(Database.SessionLocal, options.restore)
    elif options.apply:
        backup = Path(f"inline_images_{datetime.now():%Y%m%d_%H%M%S}.jsonl.gz")
        run(Database.SessionLocal, create_object_storage_client(), backup)
        print(f"backup: {backup.resolve()}")
    else:
        run(Database.SessionLocal)


if __name__ == "__main__":
    main()
