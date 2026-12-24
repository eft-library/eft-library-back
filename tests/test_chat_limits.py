"""The assistant endpoint is public, so its input and frequency are bounded."""
import unittest
from unittest.mock import patch

import httpx
from fakeredis import FakeStrictRedis
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.chat import service
from api.chat.chat_router import router
from api.live_map.chat.store import ChatStore


class ChatLimitTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            patch("util.rate_limit.get_chat_store", return_value=ChatStore(FakeStrictRedis(decode_responses=True))),
            patch.object(service, "CHAT_SESSION_PER_MINUTE", 3),
            patch.object(service, "CHAT_TOTAL_PER_MINUTE", 5),
            patch.object(httpx.AsyncClient, "stream", side_effect=httpx.ConnectError("http://10.0.0.1:9000")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def ask(self, session="a", **changes):
        return self.client.post("/stream", json={"session_id": session, "query": "질문"} | changes)

    def test_input_is_bounded(self):
        for changes in ({"query": "가" * 501}, {"query": ""}, {"history_limit": 1000}, {"rag_limit": 1000},
                        {"session": "a" * 101}):
            self.assertEqual(self.ask(**changes).status_code, 422)
        self.assertEqual(self.ask(query="가" * 500, history_limit=10).status_code, 200)

    def test_session_and_total_limits(self):
        self.assertEqual([self.ask().status_code for _ in range(4)], [200, 200, 200, 429])
        self.assertEqual([self.ask(session=str(n)).status_code for n in range(3)], [200, 200, 429])

    def test_upstream_details_are_not_returned(self):
        response = self.ask()
        self.assertIn("Agent stream connection failed", response.text)
        self.assertNotIn("10.0.0.1", response.text)
