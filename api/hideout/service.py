from sqlalchemy import text

from api.hideout.hideout_req_models import ItemType
from api.hideout.hideout_res_models import UserHideout
from api.hideout.query import HideoutQuery
from database import Database
from datetime import datetime
from typing import List, Optional
import logging
import json

logger = logging.getLogger("api.hideout")


class HideoutService:
    @staticmethod
    def _group_rows_by_key(rows, key):
        grouped = {}
        for row in rows:
            row_dict = dict(row)
            grouped.setdefault(row_dict[key], []).append(row_dict)
        return grouped

    @staticmethod
    def get_all_item_requirements():
        try:
            with Database.SessionLocal() as s:
                rows = (
                    s.execute(text(HideoutQuery.all_item_requirements_sql()))
                    .mappings()
                    .all()
                )

                items = {}
                for row in rows:
                    item_key = (row["item_id"], bool(row["in_raid"]))
                    item = items.get(item_key)
                    if item is None:
                        item = {
                            "item_id": row["item_id"],
                            "normalized_name": row["normalized_name"],
                            "name_en": row["name_en"],
                            "name_ko": row["name_ko"],
                            "name_ja": row["name_ja"],
                            "image": row["image"],
                            "width": row["width"],
                            "height": row["height"],
                            "in_raid": bool(row["in_raid"]),
                            "total_quantity": 0,
                            "requirements": [],
                        }
                        items[item_key] = item

                    item["total_quantity"] += row["quantity"]
                    item["requirements"].append(
                        {
                            "requirement_id": row["requirement_id"],
                            "hideout_level_id": row["hideout_level_id"],
                            "station_id": row["station_id"],
                            "station_normalized_name": row[
                                "station_normalized_name"
                            ],
                            "station_level": row["station_level"],
                            "station_name_en": row["station_name_en"],
                            "station_name_ko": row["station_name_ko"],
                            "station_name_ja": row["station_name_ja"],
                            "quantity": row["quantity"],
                        }
                    )

                return {"items": list(items.values())}
        except Exception as e:
            logger.error(
                f"get_all_item_requirements_v3 error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def get_station(user_email: Optional[str]):
        try:
            with Database.SessionLocal() as s:
                result = {
                    "user_hideout": None,
                    "hideout_list": [],
                }

                if user_email:
                    user_hideout = (
                        s.query(UserHideout)
                        .filter(UserHideout.email == user_email)
                        .first()
                    )
                    if user_hideout:
                        result["user_hideout"] = {
                            "email": user_hideout.email,
                            "complete_list": user_hideout.complete_list or [],
                            "item_list": user_hideout.item_list or [],
                            "update_time": user_hideout.update_time,
                        }
                    else:
                        result["user_hideout"] = {
                            "email": user_email,
                            "complete_list": [],
                            "item_list": [],
                            "update_time": None,
                        }

                hideout_master_rows = (
                    s.execute(text(HideoutQuery.hideout_master_list_sql()))
                    .mappings()
                    .all()
                )
                result["hideout_list"] = [dict(row) for row in hideout_master_rows]
                return result
        except Exception as e:
            logger.error(f"get_station_v3 error: {e}", exc_info=True)
            return None

    @staticmethod
    def _load_station_details(session, masters):
        levels_by_master = {}
        if masters:
            rows = session.execute(
                text(HideoutQuery.hideout_levels_sql()),
                {"master_ids": [master["id"] for master in masters]},
            ).mappings()
            levels_by_master = HideoutService._group_rows_by_key(rows, "master_id")

        levels = [level for group in levels_by_master.values() for level in group]
        if levels:
            HideoutService._load_level_details(session, levels)

        return [
            {"master": dict(master), "levels": levels_by_master.get(master["id"], [])}
            for master in masters
        ]

    @staticmethod
    def _load_level_details(session, levels):
        level_ids = [level["id"] for level in levels]
        for field, query in (
            ("trader_require", HideoutQuery.hideout_trader_require_sql),
            ("item_require", HideoutQuery.hideout_item_require_sql),
            ("station_require", HideoutQuery.hideout_station_require_sql),
            ("skill_require", HideoutQuery.hideout_skill_require_sql),
            ("bonus", HideoutQuery.hideout_bonus_sql),
            ("crafts", HideoutQuery.hideout_crafts_sql),
        ):
            rows = session.execute(text(query()), {"level_ids": level_ids}).mappings()
            grouped = HideoutService._group_rows_by_key(rows, "hideout_level_id")
            for level in levels:
                level[field] = grouped.get(level["id"], [])

        crafts = [craft for level in levels for craft in level["crafts"]]
        if crafts:
            rows = session.execute(
                text(HideoutQuery.hideout_craft_require_items_sql()),
                {"craft_ids": [craft["id"] for craft in crafts]},
            ).mappings()
            grouped = HideoutService._group_rows_by_key(rows, "craft_id")
            for craft in crafts:
                craft["require_items"] = grouped.get(craft["id"], [])

    @staticmethod
    def get_catalog():
        try:
            with Database.SessionLocal() as session:
                masters = session.execute(
                    text(HideoutQuery.hideout_master_list_sql())
                ).mappings().all()
                return HideoutService._load_station_details(session, masters)
        except Exception:
            logger.exception("Hideout catalog lookup failed")
            return None

    @staticmethod
    def get_station_by_normalized_name(normalized_name: str):
        try:
            with Database.SessionLocal() as session:
                master = session.execute(
                    text(HideoutQuery.hideout_master_sql()),
                    {"normalized_name": normalized_name},
                ).mappings().first()
                if master is None:
                    return None
                return HideoutService._load_station_details(session, [master])[0]
        except Exception:
            logger.exception("Hideout station lookup failed: %s", normalized_name)
            return None

    @staticmethod
    def save_station(complete_list: List[str], user_email: str):
        try:
            with Database.SessionLocal() as s:
                s.execute(
                    text(HideoutQuery.upsert_user_hideout_complete_list_sql()),
                    {
                        "email": user_email,
                        "complete_list": complete_list,
                        "update_time": datetime.utcnow(),
                    },
                )
                s.commit()
                return HideoutService.get_station(user_email)
        except Exception as e:
            logger.error(
                f"save_station_v3: {complete_list}, error: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def save_station_item(item_list: List[ItemType], user_email: str):
        try:
            item_list_json = [item.model_dump() for item in item_list]

            with Database.SessionLocal() as s:
                s.execute(
                    text(
                        HideoutQuery.upsert_user_hideout_item_list_preserve_complete_sql()
                    ),
                    {
                        "email": user_email,
                        "item_list": json.dumps(item_list_json),
                        "update_time": datetime.utcnow(),
                    },
                )
                s.commit()
                return HideoutService.get_station(user_email)
        except Exception as e:
            logger.error(
                f"save_station_item_v3: {item_list}, error: {e}",
                exc_info=True,
            )
            return None
