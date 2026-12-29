import logging

from fastapi import APIRouter, Response
from sqlalchemy.exc import DBAPIError, DisconnectionError, InterfaceError, OperationalError, TimeoutError

from api.constants import Message
from api.map_of_tarkov.service import MapOfTarkovService
from api.response import CustomResponse
from util.constants import HTTPCode

logger = logging.getLogger("api.mot")
router = APIRouter(tags=["Map Of Tarkov"])


@router.get("/v3/detail/{normalized_name}", responses={
    404: {"description": "Active map not found"},
    503: {"description": "Map database temporarily unavailable"},
    500: {"description": "Unexpected map lookup failure"},
})
def get_map_of_tarkov(normalized_name: str, response: Response):
    try:
        map_data = MapOfTarkovService.get_map_of_tarkov(normalized_name)
    except (OperationalError, InterfaceError, DisconnectionError, TimeoutError) as error:
        logger.warning("Map lookup unavailable (%s)", type(error).__name__)
        status = HTTPCode.SERVICE_UNAVAILABLE
    except Exception as error:
        if isinstance(error, DBAPIError) and error.connection_invalidated:
            logger.warning("Map database connection lost (%s)", type(error).__name__)
            status = HTTPCode.SERVICE_UNAVAILABLE
        else:
            logger.exception("Unexpected map lookup failure")
            status = HTTPCode.INTERNAL_SERVER_ERROR
    else:
        if map_data is not None:
            return CustomResponse.response(map_data, HTTPCode.OK, Message.SUCCESS)
        status = HTTPCode.NOT_FOUND

    response.status_code = status.value
    response.headers["Cache-Control"] = "no-store"
    return CustomResponse.response(None, status, Message.FAIL)
