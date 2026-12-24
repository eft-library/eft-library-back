import json
from ipaddress import ip_address
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from starlette.middleware.base import BaseHTTPMiddleware
from util.kafka_producer import produce_message
from util.api_performance import measure_external
import logging
import time
from dotenv import load_dotenv
import os
import re
from fastapi.responses import Response
from collections import defaultdict

BLOCK_EXT = re.compile(r".*\.(php|jsp|asp|exe|sh|cgi|html)$", re.IGNORECASE)
BLOCK_TRAVERSAL = re.compile(r"\.\.|\/etc\/|\/usr\/|\/var\/|\\\\|%2e%2e", re.IGNORECASE)

# 의심스러운 파라미터명 (실제 사용하는 파라미터 확인 후 조정)
SUSPICIOUS_PARAMS = {"file", "path", "include", "template", "doc"}

# 화이트리스트 경로 (필요시 추가)
SAFE_PATHS = {"/download", "/api/files"}

# 잦은 폴링으로 access log/footprint 적재에서 제외할 경로
NO_FOOTPRINT_PATHS = {"/api/deployment-notice/v3/status"}

logger = logging.getLogger("api.access")
load_dotenv()
API_RATE_LIMIT_PER_MINUTE = int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "1000"))


# Uvicorn already resolves forwarded addresses from trusted peers. Only accept
# an additional proxy header when the remaining peer is explicitly trusted.
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER", "x-real-ip")
CLIENT_IP_TRUSTED_PROXIES = {
    value.strip()
    for value in os.getenv("CLIENT_IP_TRUSTED_PROXIES", "127.0.0.1,::1").split(",")
    if value.strip()
}


def get_real_ip(request) -> str:
    peer = request.client.host if request.client else "unknown"
    if peer in CLIENT_IP_TRUSTED_PROXIES:
        forwarded = request.headers.get(CLIENT_IP_HEADER, "").strip()
        try:
            return str(ip_address(forwarded))
        except ValueError:
            pass
    return peer


class KafkaProducerMiddleware(BaseHTTPMiddleware):
    request_counts = defaultdict(list)

    async def dispatch(self, request, call_next):
        start_time = time.time()
        path = request.url.path
        real_ip = get_real_ip(request)

        # 1. Path 검사 (항상)
        if BLOCK_EXT.search(path):
            logger.warning(f"BLOCKED (path) - {real_ip} - {request.method} {path}")
            return Response(status_code=410)

        # 2. 화이트리스트가 아닌 경우만 쿼리 검사
        if path not in SAFE_PATHS:
            # 의심스러운 파라미터만 검사
            for param_name in SUSPICIOUS_PARAMS:
                param_value = request.query_params.get(param_name, "")
                if BLOCK_EXT.search(param_value) or BLOCK_TRAVERSAL.search(param_value):
                    logger.warning(
                        f"BLOCKED (param) - {real_ip} - {request.method} {path}?"
                        f"{param_name}"
                    )
                    return Response(status_code=410)

        # 3. 디렉토리 트래버설 검사 (전체 URL)
        full_url = str(request.url)
        if BLOCK_TRAVERSAL.search(full_url):
            logger.warning(f"BLOCKED (traversal) - {real_ip} - {path}")
            return Response(status_code=410)

        # Rate limiting
        now = datetime.now()
        should_track_footprint = path not in NO_FOOTPRINT_PATHS

        if should_track_footprint:
            self.request_counts[real_ip] = [
                t
                for t in self.request_counts[real_ip]
                if now - t < timedelta(minutes=1)
            ]

            if len(self.request_counts[real_ip]) >= API_RATE_LIMIT_PER_MINUTE:
                logger.warning(f"Rate limit exceeded: {real_ip}")
                return Response(status_code=429)

            self.request_counts[real_ip].append(now)

        response = await call_next(request)
        process_time = time.time() - start_time

        if not should_track_footprint:
            return response

        # if real_ip != os.getenv("IP"):
        logger.info(
            f'{real_ip} - "{request.method} {path}" '
            f"{response.status_code} - {process_time:.3f}s"
        )
        data = {
            "method": request.method,
            "link": path,
            "footprint_time": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),
        }
        with measure_external(kafka=True):
            produce_message(json.dumps(data))

        return response
