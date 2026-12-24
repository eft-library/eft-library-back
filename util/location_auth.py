"""Location socket authentication with explicit invalid-token vs outage handling."""
import asyncio
import json
import logging
import os
from contextlib import suppress

import requests
from fastapi import HTTPException, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketState

from util.auth import resolve_google_account_email
from util.google_client import require_own_client
from util.http_exceptions import HttpError

logger = logging.getLogger('ws.location.auth.v3')


def verify_location_token(token):
    url = os.getenv('GOOGLE_TOKEN_INFO_URL')
    if not url:
        raise HttpError.AUTH_SERVICE_UNAVAILABLE.exception()
    try:
        api_response = requests.get(url, params={'access_token':token}, timeout=5)
        if api_response.status_code in (400, 401):
            raise HttpError.AUTH_REQUIRED.exception()
        if api_response.status_code != 200:
            raise HttpError.AUTH_SERVICE_UNAVAILABLE.exception()
        data = api_response.json()
        if not isinstance(data, dict) or not isinstance(data.get('email'), str) or not data['email']:
            raise HttpError.AUTH_SERVICE_UNAVAILABLE.exception()
        require_own_client(data)
        if data.get('verified_email', data.get('email_verified')) in (False, 'false'):
            raise HttpError.INVALID_TOKEN.exception()
        return resolve_google_account_email(data['email'], data.get('sub') or data.get('user_id'))
    except (requests.RequestException, ValueError):
        raise HttpError.AUTH_SERVICE_UNAVAILABLE.exception() from None


async def accept_once(websocket):
    if getattr(websocket, 'application_state', None) != WebSocketState.CONNECTED:
        await websocket.accept()


async def receive_location_token(websocket):
    """Read {"type": "auth", "token": "..."} so that the token never appears in a URL."""
    try:
        async with asyncio.timeout(10):
            await websocket.accept()
            message = json.loads(await websocket.receive_text())
        token = message['token'] if message['type'] == 'auth' else None
        if not isinstance(token, str) or not 0 < len(token) <= 4096:
            raise ValueError
        return token
    except (TimeoutError, ValueError, KeyError, TypeError):
        with suppress(WebSocketDisconnect, RuntimeError, TimeoutError, OSError):
            await asyncio.wait_for(websocket.close(code=1008), 5)
    except (WebSocketDisconnect, RuntimeError):
        pass
    return None


async def authenticate_location_socket(websocket, token=None):
    if token is None:
        token = await receive_location_token(websocket)
        if token is None:
            return None
    try:
        return await run_in_threadpool(verify_location_token, token)
    except HTTPException as error:
        expired = error.status_code == 401
        if expired:
            logger.info('location_auth_failed status=%s', error.status_code)
        else:
            logger.warning('location_auth_failed status=%s', error.status_code)
        # Accept the transport before closing so browsers receive a close code,
        # rather than an opaque HTTP handshake failure / 1006.
        with suppress(WebSocketDisconnect, RuntimeError, TimeoutError, OSError):
            await asyncio.wait_for(accept_once(websocket), 5)
            await asyncio.wait_for(websocket.send_json({
                'type':'location_connection_status',
                'status':'auth-required' if expired else 'reconnecting',
            }), 5)
            await asyncio.wait_for(websocket.close(code=4401 if expired else 1013), 5)
        return None
