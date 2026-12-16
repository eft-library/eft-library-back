"""Per-request diagnostics for the selected platform API routes."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
import json
import logging
import re
from time import perf_counter


ROUTES = {
    "item": ("info/{normalized_name}", "list/{item_type}"),
    "quest": ("all", "feed", "detail/{normalized_name}",
              "list-with-trader/{trader_normalized_name}", "completion-graph"),
    "price": ("search", "top", "seasons"),
    "live-map": ("detail/{normalized_name}", "raid-duration/{normalized_name}",
                 "btr-routes/{normalized_name}", "quest/{quest_id_or_normalized_name}",
                 "story/{story_id}", "event/{event_id}", "user-roadmap", "save-roadmap"),
    "user": ("user-info",),
}
ROUTE_PATTERNS = [
    (template, re.compile(re.sub(r"\{[^}]+\}", "[^/]+", template)))
    for group, paths in ROUTES.items()
    for path in paths
    for template in (f"/{group}/v3/{path}",)
]
logger = logging.getLogger("api.performance")


def route_template(path, prefix):
    if not path.startswith(prefix + "/"):
        return None
    path = path[len(prefix):]
    for route, pattern in ROUTE_PATTERNS:
        if pattern.fullmatch(path):
            return prefix + route
    return None


@dataclass
class RequestPerformance:
    db_queries: int = 0
    db_ms: float = 0.0
    external_calls: int = 0
    external_ms: float = 0.0
    kafka_ms: float = 0.0


current_request = ContextVar("api_performance", default=None)


@contextmanager
def measure_external(*, kafka=False):
    stats = current_request.get()
    if stats is None:
        yield
        return

    start = perf_counter()
    try:
        yield
    finally:
        elapsed = (perf_counter() - start) * 1000
        stats.external_calls += 1
        stats.external_ms += elapsed
        if kafka:
            stats.kafka_ms += elapsed


class ApiPerformanceMiddleware:
    def __init__(self, app, prefix):
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope, receive, send):
        route = (
            route_template(scope["path"], self.prefix)
            if scope["type"] == "http" and scope["method"] in {"GET", "POST"}
            else None
        )
        if route is None:
            await self.app(scope, receive, send)
            return

        start = perf_counter()
        stats = RequestPerformance()
        token = current_request.set(stats)
        status = None
        response_bytes = 0
        completed_at = None
        failed = False

        async def measured_send(message):
            nonlocal status, response_bytes, completed_at
            await send(message)
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                response_bytes += len(message.get("body", b""))
                if not message.get("more_body", False):
                    completed_at = perf_counter()

        try:
            await self.app(scope, receive, measured_send)
        except Exception:
            failed = True
            raise
        finally:
            current_request.reset(token)
            if status is not None or failed:
                logger.info("api_performance %s", json.dumps({
                    "method": scope["method"],
                    "route": route,
                    "status": 500 if status is None else status,
                    "duration_ms": round(((completed_at or perf_counter()) - start) * 1000, 3),
                    "response_bytes": response_bytes if completed_at is not None else None,
                    **asdict(stats),
                }, separators=(",", ":")))
