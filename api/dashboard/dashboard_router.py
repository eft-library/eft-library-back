from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from api.dashboard.service import DashboardService
from api.response import CustomResponse
from util.constants import HTTPCode
from api.constants import Message
from api.user.permission import require_admin
from api.user.util import UserUtil
from database import Database
from util.auth import BearerToken

router = APIRouter(tags=["Dashboard"])
oauth2_scheme = BearerToken(tokenUrl="token")


@router.get("/v3/analysis", include_in_schema=False)
def get_analysis(
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    token: str = Depends(oauth2_scheme),
):
    user_email = UserUtil.verify_google_token(token)
    with Database.SessionLocal() as session:
        require_admin(session, user_email)
    chart_data = DashboardService.get_chart_data(start_date, end_date)
    if chart_data is None:
        return CustomResponse.response(None, HTTPCode.OK, Message.FAIL)
    return CustomResponse.response(chart_data, HTTPCode.OK, Message.SUCCESS)
