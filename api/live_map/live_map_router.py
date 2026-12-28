from typing import Optional

from fastapi import APIRouter, Depends, Response
from util.auth import BearerToken
from api.constants import Message
from api.live_map import drawings
from api.live_map.service import LiveMapService
from api.roadmap.roadmap_req_models import SaveRoadmap
from api.roadmap.roadmap_service import RoadmapService
from api.response import CustomResponse
from api.user.util import UserUtil
from util.constants import HTTPCode

router = APIRouter(tags=["Live Map"])
oauth2_scheme = BearerToken(tokenUrl="token", auto_error=False)
drawings_auth = BearerToken(tokenUrl="token")


def drawing_owner(response: Response, token: str = Depends(drawings_auth)) -> str:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return UserUtil.verify_google_token(access_token=token)


@router.get("/v3/drawings/{map_id}/{floor_id}")
def get_drawing(map_id: str, floor_id: str, user_email: str = Depends(drawing_owner)):
    drawing = drawings.get_drawing(user_email, map_id, floor_id)
    return CustomResponse.response(drawing, HTTPCode.OK, Message.SUCCESS)


@router.put("/v3/drawings/{map_id}/{floor_id}")
def save_drawing(
    map_id: str, floor_id: str, data: drawings.SaveDrawing, user_email: str = Depends(drawing_owner)
):
    saved = drawings.save_drawing(user_email, map_id, floor_id, data)
    return CustomResponse.response(saved, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/detail/{normalized_name}")
def get_live_map(normalized_name: str):
    live_map = LiveMapService.get_live_map(normalized_name)
    if live_map is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(live_map, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/raid-duration/{normalized_name}")
def get_live_map_raid_duration(normalized_name: str):
    duration = LiveMapService.get_raid_duration(normalized_name)
    if duration is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(duration, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/btr-routes/{normalized_name}")
def get_live_map_btr_routes(normalized_name: str):
    routes = LiveMapService.get_btr_routes(normalized_name)
    if routes is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(routes, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/quest/{quest_id_or_normalized_name}")
def get_live_map_quest_detail(quest_id_or_normalized_name: str):
    quest = LiveMapService.get_quest_detail(quest_id_or_normalized_name)
    if quest is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(quest, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/story/{story_id}")
def get_live_map_story_detail(story_id: str):
    story = LiveMapService.get_story_detail(story_id)
    if story is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(story, HTTPCode.OK, Message.SUCCESS)


@router.get("/v3/event/{event_id}")
def get_live_map_event_detail(event_id: str):
    event = LiveMapService.get_event_detail(event_id)
    if event is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(event, HTTPCode.OK, Message.SUCCESS)


@router.get(
    "/v3/user-roadmap",
    include_in_schema=False,
)
def get_live_map_user_roadmap(token: Optional[str] = Depends(oauth2_scheme)):
    user_email: Optional[str] = None
    if token:
        user_email = UserUtil.verify_google_token(access_token=token)

    user_roadmap = RoadmapService.get_user_roadmap(user_email)
    if user_roadmap is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(user_roadmap, HTTPCode.OK, Message.SUCCESS)


@router.post(
    "/v3/save-roadmap",
    include_in_schema=False,
)
def save_live_map_roadmap(
    roadmap: SaveRoadmap, token: str = Depends(oauth2_scheme)
):
    user_email = UserUtil.verify_google_token(access_token=token)
    if user_email:
        result = RoadmapService.save_roadmap(roadmap.questList, user_email)
        if result is None:
            return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
        return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
    return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
