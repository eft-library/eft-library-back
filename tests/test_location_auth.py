import os
import unittest
from unittest.mock import Mock, patch

import requests
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from util.location_auth import accept_once, authenticate_location_socket


class LocationAuthTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()

        @self.app.websocket('/ws')
        async def endpoint(socket: WebSocket, token: str | None = None):
            email = await authenticate_location_socket(socket, token)
            if email:
                await accept_once(socket)
                await socket.send_json({'email': email})
                await socket.close()

    def connect(self, api_response=None, error=None):
        with patch.dict(os.environ, {'GOOGLE_TOKEN_INFO_URL': 'https://auth.example.test/tokeninfo', 'GOOGLE_CLIENT_IDS': 'test-client'}), \
             patch('util.location_auth.requests.get', return_value=api_response, side_effect=error) as request, \
             TestClient(self.app) as client:
            with client.websocket_connect('/ws?token=test-token') as socket:
                socket_packet = socket.receive_json()
                close = socket.receive()
            request.assert_called_once_with('https://auth.example.test/tokeninfo', params={'access_token': 'test-token'}, timeout=5)
            return socket_packet, close['code']

    def first_message(self, message, status=200):
        response = Mock(status_code=status, json=lambda: {'email': 'test@example.com', 'aud': 'test-client'})
        with patch.dict(os.environ, {'GOOGLE_TOKEN_INFO_URL': 'https://auth.example.test/tokeninfo', 'GOOGLE_CLIENT_IDS': 'test-client'}), \
             patch('util.location_auth.requests.get', return_value=response) as request, \
             TestClient(self.app) as client, client.websocket_connect('/ws') as socket:
            socket.send_text(message)
            received = socket.receive()
            return received, request

    def test_token_in_first_message(self):
        received, request = self.first_message('{"type": "auth", "token": "test-token"}')
        self.assertIn('test@example.com', received['text'])
        self.assertEqual(request.call_args.kwargs['params'], {'access_token': 'test-token'})
        received, _ = self.first_message('{"type": "auth", "token": "expired"}', status=401)
        self.assertIn('auth-required', received['text'])

    def test_other_first_messages_are_refused(self):
        for message in ('ping', '[]', '{}', '{"type": "auth"}', '{"type": "auth", "token": ""}', '{"type": "auth", "token": 1}',
                        '{"type": "x", "token": "t"}', '{"type": "auth", "token": "' + 'a' * 4097 + '"}'):
            with self.subTest(message=message[:40]):
                received, request = self.first_message(message)
                self.assertEqual((received['type'], received['code']), ('websocket.close', 1008))
                request.assert_not_called()

    def test_valid_token_reaches_subscription_handler(self):
        socket_packet, code = self.connect(Mock(status_code=200, json=lambda: {'email': 'test@example.com', 'aud': 'test-client'}))
        self.assertEqual(socket_packet, {'email': 'test@example.com'})
        self.assertEqual(code, 1000)

    def test_invalid_token_requests_login(self):
        for status in (400, 401):
            with self.subTest(status=status):
                socket_packet, code = self.connect(Mock(status_code=status))
                self.assertEqual(socket_packet['status'], 'auth-required')
                self.assertEqual(code, 4401)

    def test_provider_outage_remains_retryable(self):
        for status in (403, 429, 500, 503):
            with self.subTest(status=status):
                socket_packet, code = self.connect(Mock(status_code=status))
                self.assertEqual(socket_packet['status'], 'reconnecting')
                self.assertEqual(code, 1013)
        for error in (requests.Timeout(), requests.ConnectionError()):
            socket_packet, code = self.connect(error=error)
            self.assertEqual(code, 1013)

    def test_malformed_provider_response_is_not_logout(self):
        for value in ({}, [], {'email': None}):
            socket_packet, code = self.connect(Mock(status_code=200, json=lambda: value))
            self.assertEqual(code, 1013)
