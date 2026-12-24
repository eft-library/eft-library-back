"""Accept only Google tokens that were issued to our own application."""
import logging
import os

from util.http_exceptions import HttpError

logger = logging.getLogger("api.auth.google")


def require_own_client(token_info: dict) -> None:
    """Compare the token audience with GOOGLE_CLIENT_IDS (comma separated).

    Without this check a token obtained by any other site that uses Google login
    also works here. The variable must hold the client id the frontend signs in with.
    """
    allowed = {value.strip() for value in os.getenv("GOOGLE_CLIENT_IDS", "").split(",") if value.strip()}
    if not allowed:
        logger.warning("GOOGLE_CLIENT_IDS is not set")
        raise HttpError.AUTH_SERVICE_UNAVAILABLE.exception()
    # tokeninfo v3 returns aud, older versions return audience/issued_to.
    audience = token_info.get("aud") or token_info.get("audience") or token_info.get("issued_to")
    if not isinstance(audience, str) or audience not in allowed:
        logger.warning("Google token issued to another client was rejected")
        raise HttpError.INVALID_TOKEN.exception(headers={"WWW-Authenticate": "Bearer"})
