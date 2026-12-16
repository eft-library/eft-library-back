from fastapi import APIRouter, Body, Request
from typing import Annotated
from api.where_am_i.analytics import DesktopAnalyticsRoute
from api.response import CustomResponse
from util.constants import HTTPCode
from api.constants import Message
from api.where_am_i.req_models import (
    CheckWpfUser,
    LogLocationRequest,
    RaidStateRequest,
    ReqWhereAmI,
)
from api.where_am_i.service import WhereAmIService
from api.where_am_i.path_reports import router as path_reports_router
from api.where_am_i.metadata import router as metadata_router

router = APIRouter(tags=["WhereAmI"], route_class=DesktopAnalyticsRoute)
router.include_router(path_reports_router)
router.include_router(metadata_router)


@router.post(
    "/check-wpf-user",
    include_in_schema=False,
)
def check_wpf_user(user: CheckWpfUser):
    result = WhereAmIService.check_wpf_user(user.email)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post(
    "/send-location",
    summary="스크린샷 위치 보내기",
    description=(
        "데스크톱 앱과 같은 방식으로 스크린샷 파일명에 담긴 게임 좌표를 보냅니다. "
        "라이브맵에서 테스트 계정으로 로그인하고 스크린샷을 찍은 지도를 열어 둔 뒤, "
        "같은 계정의 이메일과 스크린샷 파일명 전체를 입력하세요. "
        "응답이 `msg: OK`, `data: true`이면 라이브맵에 위치 마커가 표시되는지 확인하세요. "
        "전송 요청은 저장됩니다."
    ),
)
async def send_location(
    where_am_i: Annotated[
        ReqWhereAmI,
        Body(openapi_examples={
            "screenshot": {
                "summary": "게임 스크린샷 파일명",
                "value": {
                    "email": "test-player@example.com",
                    "location": (
                        "2026-10-20[13-00]_65.75, -1.12, -28.62_"
                        "-0.09186, -0.59812, 0.06933, -0.79310_15.47 (0).png"
                    ),
                },
            },
        }),
    ],
):
    result = await WhereAmIService.send_location(where_am_i)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/send-raid-state", include_in_schema=False)
async def send_raid_state(raid_state: RaidStateRequest, request: Request):
    result = await WhereAmIService.send_raid_state(
        raid_state, analytics_context=request.state.desktop_analytics)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)


@router.post("/v3/send-log-location", include_in_schema=False)
async def send_log_location(location: LogLocationRequest):
    result = await WhereAmIService.send_log_location(location)
    if result is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(result, HTTPCode.OK, Message.SUCCESS)
