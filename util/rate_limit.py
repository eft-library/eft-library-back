"""Shared sliding-window limits stored in Redis, so every worker counts together."""
import logging
from uuid import uuid4

from redis.exceptions import RedisError

from api.live_map.chat.store import ChatStore, get_chat_store
from util.http_exceptions import HttpError

logger = logging.getLogger("api.rate_limit")


def consume_limit(name: str, key: str, limit: int, seconds: int) -> None:
    """Count one use of ``name`` by ``key`` and raise 429 above ``limit`` per ``seconds``."""
    try:
        retry = get_chat_store().client.eval(
            ChatStore.rate_script, 1, f"rate-limit:{name}:{key}", limit, seconds, str(uuid4()))
    except RedisError:
        logger.warning("rate_limit_unavailable name=%s", name, exc_info=True)
        raise HttpError.RATE_LIMIT_UNAVAILABLE.exception() from None
    if int(retry):
        raise HttpError.TOO_MANY_REQUESTS.exception(headers={"Retry-After": str(int(retry))})
