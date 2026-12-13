from fastapi import APIRouter

from api.achievement.service import get_achievements
from api.constants import Message
from api.response import CustomResponse
from util.constants import HTTPCode

router = APIRouter(tags=["Achievement"])


@router.get("/v3/all")
def get_all_achievements():
    return CustomResponse.response(get_achievements(), HTTPCode.OK, Message.SUCCESS)
