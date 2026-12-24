"""Keep account emails inside the server.

Rows are still keyed by email in the database. At the API boundary every
``*_email`` field becomes ``*_id`` holding ``user_info.public_id``, a random
value that cannot be turned back into an address by a client.
"""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from api.user.util import UserUtil
from util.http_exceptions import HttpError

SUFFIX = "_email"


def _emails(value, found: set) -> set:
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and key.endswith(SUFFIX):
                if isinstance(item, str) and item:
                    found.add(item)
            else:
                _emails(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _emails(item, found)
    return found


def _replace(value, ids: dict):
    if isinstance(value, dict):
        return {
            (key[:-len(SUFFIX)] + "_id" if isinstance(key, str) and key.endswith(SUFFIX) else key):
            (ids.get(item) if isinstance(key, str) and key.endswith(SUFFIX) else _replace(item, ids))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_replace(item, ids) for item in value]
    return value


def hide_emails(session, payload):
    """Return a copy of ``payload`` with every ``*_email`` replaced by a public id."""
    emails = _emails(payload, set())
    ids = {}
    if emails:
        rows = session.execute(
            text("SELECT email, public_id::text FROM user_info WHERE email = ANY(:emails)"),
            {"emails": sorted(emails)},
        )
        ids = {email: public_id for email, public_id in rows}
    return _replace(payload, ids)


def drop_emails(value):
    """Remove ``*_email`` fields where no database session is available (web sockets)."""
    if isinstance(value, dict):
        return {key: drop_emails(item) for key, item in value.items()
                if not (isinstance(key, str) and key.endswith(SUFFIX))}
    if isinstance(value, list):
        return [drop_emails(item) for item in value]
    return value


def email_of(session, public_id: str) -> str:
    try:
        value = str(UUID(public_id))
    except (ValueError, AttributeError, TypeError):
        raise HttpError.USER_NOT_FOUND.exception() from None
    email = session.scalar(
        text("SELECT email FROM user_info WHERE public_id = CAST(:public_id AS uuid)"),
        {"public_id": value},
    )
    if email is None:
        raise HttpError.USER_NOT_FOUND.exception()
    return email


def viewer_email(token: str | None) -> str | None:
    """Identify an optional viewer. Reading a public page never fails on a stale token."""
    if not token:
        return None
    try:
        return UserUtil.verify_google_token(access_token=token)
    except HTTPException:
        return None
