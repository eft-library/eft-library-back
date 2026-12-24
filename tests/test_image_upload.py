"""Uploads need a login, a real image, a size limit and a daily limit."""
import io
import unittest
from unittest.mock import patch

from fakeredis import FakeStrictRedis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from redis.exceptions import ConnectionError as RedisConnectionError

from api.community import service
from api.community.community_router import router
from api.live_map.chat.store import ChatStore


def picture(size=(40, 30), kind="PNG"):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, kind)
    return buffer.getvalue()


class ImageUploadTest(unittest.TestCase):
    def setUp(self):
        self.redis = FakeStrictRedis(decode_responses=True)
        self.start(patch("util.rate_limit.get_chat_store", return_value=ChatStore(self.redis)))
        self.storage = self.start(patch.object(service, "object_storage_client"))
        self.verify = self.start(patch("api.user.util.verify_google_access_token",
                                       side_effect=lambda token: f"{token}@example.test"))
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def upload(self, data, user="member", name="a b.png"):
        headers = {"Authorization": f"Bearer {user}"} if user else {}
        return self.client.post("/v3/upload-image", files={"file": (name, data)}, headers=headers)

    def test_login_is_required(self):
        from util.auth import verify_google_access_token
        self.verify.side_effect = verify_google_access_token
        self.assertEqual(self.upload(picture(), user=None).status_code, 401)
        self.storage.put_object.assert_not_called()

    def test_image_is_stored_as_webp_without_the_original_name(self):
        for kind in ("PNG", "JPEG", "GIF", "WEBP", "BMP"):
            response = self.upload(picture(kind=kind), name="../../홍길동 사진.png")
            self.assertEqual(response.status_code, 200, response.text)
            url = response.json()["data"]["image_url"]
            self.assertRegex(url, r"^https://image\.eftlibrary\.com/eftlibrary/tkl_community/posts_image/\d+_[0-9a-f]{32}\.webp$")
        stored = self.storage.put_object.call_args.kwargs
        self.assertEqual(stored["content_type"], "image/webp")
        self.assertEqual(Image.open(stored["data"]).format, "WEBP")

    def test_other_files_and_large_files_are_rejected(self):
        for data in (b"<script>", b"", b"%PDF-1.4 text", picture()[:20]):
            self.assertEqual(self.upload(data).status_code, 415)
        with patch.object(service, "image_max_pixels", 100):
            self.assertEqual(self.upload(picture()).status_code, 413)
        with patch.object(service, "image_max_bytes", 10):
            self.assertEqual(self.upload(picture()).status_code, 413)
        self.storage.put_object.assert_not_called()

    def test_daily_limit_is_per_member(self):
        with patch.object(service, "image_daily_limit", 2):
            self.assertEqual([self.upload(picture()).status_code for _ in range(3)], [200, 200, 429])
            self.assertGreater(int(self.upload(picture()).headers["Retry-After"]), 80000)
            self.assertEqual(self.upload(picture(), user="other").status_code, 200)
        self.assertNotIn("example.test", " ".join(self.redis.keys()))

    def test_storage_errors_do_not_leak_details(self):
        self.storage.put_object.side_effect = RuntimeError("http://10.0.0.1:9000 refused")
        response = self.upload(picture())
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("10.0.0.1", response.text)
        with patch.object(self.redis, "eval", side_effect=RedisConnectionError):
            self.assertEqual(self.upload(picture()).status_code, 503)
