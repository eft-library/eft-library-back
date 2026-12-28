import logging
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from api.live_map.models import LiveMapDrawing, LiveMapFloor
from api.map.models import Map
from api.user.user_res_models import User
from database import Database
from util.http_exceptions import HttpError

logger = logging.getLogger(__name__)
MAX_POINTS = 20_000
MAX_STROKES = 1_000


class DrawingPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lat: FiniteFloat
    lng: FiniteFloat


class DrawingStroke(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    color: str = Field(pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
    erase: bool
    points: list[DrawingPoint] = Field(min_length=1, max_length=MAX_POINTS)
    width: float = Field(gt=0, le=48)
    zoom: float = Field(ge=-2, le=4)
    # Preserve the eraser scope when a multi-author drawing is copied.
    layer_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$", exclude_if=lambda value: value is None
    )


class SaveDrawing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=0, le=2**53 - 1)
    strokes: list[DrawingStroke] = Field(max_length=MAX_STROKES)

    @model_validator(mode="after")
    def limit_points(self):
        if sum(len(stroke.points) for stroke in self.strokes) > MAX_POINTS:
            raise ValueError("too many drawing points")
        return self


class DrawingVersion(BaseModel):
    version: int
    update_time: datetime | None


class Drawing(DrawingVersion):
    strokes: list[DrawingStroke]


def _check_scope(session, user_email: str, map_id: str, floor_id: str):
    if session.scalar(select(User.email).where(User.email == user_email)) is None:
        raise HttpError.USER_NOT_FOUND.exception()
    floor = session.scalar(
        select(LiveMapFloor.id)
        .join(Map, Map.id == LiveMapFloor.map_id)
        .where(Map.id == map_id, LiveMapFloor.id == floor_id)
    )
    if floor is None:
        raise HttpError.FLOOR_NOT_IN_MAP.exception()


def get_drawing(user_email: str, map_id: str, floor_id: str) -> Drawing:
    try:
        with Database.SessionLocal() as session:
            _check_scope(session, user_email, map_id, floor_id)
            drawing = session.get(LiveMapDrawing, (user_email, floor_id))
            if drawing is None:
                return Drawing(version=0, update_time=None, strokes=[])
            return Drawing(
                version=drawing.version, update_time=drawing.update_time, strokes=drawing.strokes
            )
    except SQLAlchemyError as error:
        logger.error("Drawing lookup failed (%s)", type(error).__name__)
        raise HttpError.DRAWING_STORAGE_UNAVAILABLE.exception() from None


def save_drawing(user_email: str, map_id: str, floor_id: str, data: SaveDrawing) -> DrawingVersion:
    # A clear is a versioned empty drawing. Deleting the row would allow stale creates.
    strokes = data.model_dump()["strokes"]
    if data.version == 0:
        statement = (
            insert(LiveMapDrawing)
            .values(user_email=user_email, floor_id=floor_id, strokes=strokes, version=1)
            .on_conflict_do_nothing(index_elements=["user_email", "floor_id"])
        )
    else:
        statement = (
            update(LiveMapDrawing)
            .where(
                LiveMapDrawing.user_email == user_email,
                LiveMapDrawing.floor_id == floor_id,
                LiveMapDrawing.version == data.version,
            )
            .values(strokes=strokes, version=LiveMapDrawing.version + 1, update_time=func.now())
        )
    try:
        with Database.SessionLocal.begin() as session:
            _check_scope(session, user_email, map_id, floor_id)
            saved = session.execute(
                statement.returning(LiveMapDrawing.version, LiveMapDrawing.update_time)
            ).one_or_none()
            if saved is None:
                raise HttpError.DRAWING_VERSION_CONFLICT.exception()
            return DrawingVersion(version=saved.version, update_time=saved.update_time)
    except SQLAlchemyError as error:
        logger.error("Drawing save failed (%s)", type(error).__name__)
        raise HttpError.DRAWING_STORAGE_UNAVAILABLE.exception() from None
