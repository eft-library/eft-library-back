"""Server-side permission checks shared by lounge and user endpoints.

A verified Google token only proves who is calling. Hiding a button in the
frontend is not a permission check, so ownership and roles are checked here.
"""
from sqlalchemy import select, text

from api.user.user_res_models import User
from util.http_exceptions import HttpError


def require_admin(session, user_email: str) -> None:
    if session.scalar(select(User.is_admin).where(User.email == user_email)) is not True:
        raise HttpError.ADMIN_REQUIRED.exception()


def require_not_restricted(session, user_email: str) -> None:
    """Reject writes while the most recent penalty is active (null end = permanent)."""
    restricted = session.scalar(text("""
        SELECT end_time IS NULL OR end_time > now()
        FROM user_penalty
        WHERE email = :user_email
        ORDER BY start_time DESC
        LIMIT 1
    """), {"user_email": user_email})
    if restricted:
        raise HttpError.USER_RESTRICTED.exception()
