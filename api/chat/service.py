import hashlib
import httpx
import json
import logging
import os
from api.chat.chat_req_models import ChatRequest
from api.chat.chat_res_models import RagSearch
from database import DataBaseConnector
from util.rate_limit import consume_limit

log = logging.getLogger(__name__)

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL")
MCP_CHAT_STREAM_URL = f"{MCP_SERVER_URL}/api/rag/v3/chat/stream"
CHAT_SESSION_PER_MINUTE = int(os.getenv("CHAT_SESSION_PER_MINUTE", "10"))
CHAT_TOTAL_PER_MINUTE = int(os.getenv("CHAT_TOTAL_PER_MINUTE", "60"))


def get_chat_search():
    try:
        with DataBaseConnector.SessionLocal() as s:
            search_list = s.query(RagSearch).all()
            return search_list
    except Exception as e:
        log.error(
            f"get_chat_search error: {e}",
            exc_info=True,
        )
        return None


def limit_chat(session_id: str) -> None:
    """The model runs on one server: limit each conversation and the service as a whole."""
    consume_limit("chat-session", hashlib.sha256(session_id.encode()).hexdigest(), CHAT_SESSION_PER_MINUTE, 60)
    consume_limit("chat-total", "all", CHAT_TOTAL_PER_MINUTE, 60)


async def request_chat_stream(req: ChatRequest):
    domain = req.domain
    if domain in ("", "string"):
        domain = None

    payload = {
        "session_id": req.session_id,
        "query": req.query,
        "lang": req.lang,
        "domain": domain,
    }
    if req.rag_limit is not None and req.rag_limit > 0:
        payload["rag_limit"] = req.rag_limit
    if req.history_limit is not None and req.history_limit > 0:
        payload["history_limit"] = req.history_limit

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", MCP_CHAT_STREAM_URL, json=payload) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    message = body.decode("utf-8", errors="replace")
                    log.error(
                        "MCP chat stream error status=%s body=%s",
                        resp.status_code,
                        message[:1000],
                    )
                    yield _sse_error(f"Agent server returned HTTP {resp.status_code}")
                    yield _sse_done()
                    return

                async for line in resp.aiter_lines():
                    if line:
                        yield f"{line}\n\n"
    except httpx.HTTPError as e:
        log.error("MCP chat stream connection error: %s", e, exc_info=True)
        yield _sse_error("Agent stream connection failed")
        yield _sse_done()
    except Exception as e:
        log.error("chat stream proxy error: %s", e, exc_info=True)
        yield _sse_error("Chat stream proxy failed")
        yield _sse_done()


def _sse_error(message: str) -> str:
    # Upstream details can contain internal addresses; they stay in the server log.
    payload = {"type": "error", "message": message}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _sse_done() -> str:
    return f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
