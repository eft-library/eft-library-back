"""Lists carry previews only, and embedded pictures can be moved out of posts."""
import base64
import importlib.util
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from api.community.community_router import router as community_router
from api.user.user_router import router as user_router
from database import Database
from scripts.move_inline_images import restore, run

ROOT = Path(__file__).parents[1]
TABLES = ("user_info", "user_penalty", "user_block", "user_follows", "information", "community_posts", "community_posts_views",
          "community_posts_reactions", "community_posts_bookmark", "community_posts_hot_issue", "community_comments")


def inline(size=(300, 200)):
    buffer = io.BytesIO()
    Image.effect_noise(size, 90).convert("RGB").save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


@unittest.skipUnless(importlib.util.find_spec("pgserver"), "Install pgserver for isolated PostgreSQL tests")
class LoungeWeightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pgserver
        directory = tempfile.TemporaryDirectory(prefix="lounge-weight-")
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        server = pgserver.get_server(cls.root / "postgres", cleanup_mode="delete")
        cls.addClassCleanup(server.cleanup)
        cls.engine = create_engine(server.get_uri())
        cls.addClassCleanup(cls.engine.dispose)
        source = (ROOT / "platform_db.sql").read_text(encoding="utf-8")
        with cls.engine.begin() as connection:
            connection.exec_driver_sql("CREATE DOMAIN ltree AS text")
            for name in TABLES:
                match = re.search(rf"create table if not exists {name}\s*\(.*?\n\s*\);", source, re.S | re.I)
                connection.exec_driver_sql(match.group())

    def setUp(self):
        self.sessions = sessionmaker(self.engine)
        self.picture = inline()
        self.contents = (f'<p>첫 줄</p><img alt="하나" src="{self.picture}"><p>둘</p>'
                         f'<img src="{self.picture}" width="300"><img src="data:image/png;base64,AAAA">'
                         '<img src="https://image.eftlibrary.com/old.webp">')
        with self.engine.begin() as connection:
            connection.exec_driver_sql("TRUNCATE " + ", ".join(TABLES))
            connection.execute(text("INSERT INTO user_info(email, nickname) VALUES ('a@example.test', '회원')"))
            connection.execute(text("""
                INSERT INTO community_posts(id, slug, user_email, category, title, contents) VALUES
                    (1, 'one', 'a@example.test', 'free', '하나', :contents),
                    (2, 'two', 'a@example.test', 'free', '둘', '<p>가벼운 글</p>')"""), {"contents": self.contents})
            connection.execute(text("INSERT INTO community_posts_bookmark(email, post_id) VALUES ('a@example.test', 1)"))
            connection.execute(text("INSERT INTO community_comments(id, post_id, user_email, contents) "
                                    "VALUES ('c', 1, 'a@example.test', '댓글')"))
            connection.execute(text("INSERT INTO community_posts_hot_issue(post_id) VALUES (1)"))
        for patcher in (patch.object(Database, "SessionLocal", self.sessions),
                        patch("api.user.util.verify_google_access_token", return_value="a@example.test")):
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(community_router, prefix="/community")
        app.include_router(user_router, prefix="/user")
        self.client = TestClient(app, headers={"Authorization": "Bearer a"})
        self.addCleanup(self.client.close)

    def post(self, post_id=1):
        with self.engine.begin() as connection:
            return connection.execute(text("SELECT contents, thumbnail, update_time FROM community_posts WHERE id = :id"),
                                      {"id": post_id}).one()

    def test_lists_never_return_whole_posts(self):
        detail = {"url": "1-one", "user_email": "", "page_category": "", "compact": False}
        responses = [self.client.get("/community" + path) for path in (
            "/v3/get/all?page_num=1", "/v3/get/free?page_num=1&preview=false", "/v3/get/issue?page_num=1",
            "/v3/search?page_num=1&word=하나&search_type=all", "/v3/side-post")]
        responses += [self.client.get(f"/user/v3/my-page/{name}?page_num=1") for name in ("posts", "comments", "bookmarks")]
        for response in responses:
            self.assertIn("첫 줄", response.text)
            self.assertNotIn("data:image", response.text)
            self.assertLess(len(response.content), 3000)
        data = self.client.post("/community/v3/detail", json=detail).json()["data"]
        self.assertEqual(data["post_detail"]["contents"], self.contents)
        self.assertNotIn("data:image", str(data["posts"]))

    def test_check_does_not_change_anything(self):
        total = run(self.sessions, out=lambda _: None)
        self.assertEqual((total["posts"], total["images"], total["failed"]), (1, 2, 1))
        self.assertEqual(self.post().contents, self.contents)

    def test_apply_and_restore(self):
        client, backup, before = Mock(), self.root / "backup.jsonl.gz", self.post()
        run(self.sessions, client, backup, out=lambda _: None)
        after = self.post()
        self.assertEqual(after.contents.count("https://image.eftlibrary.com/eftlibrary/tkl_community/posts_image/inline_"), 2)
        self.assertIn('width="300"', after.contents)
        self.assertIn("data:image/png;base64,AAAA", after.contents)  # Broken data is left alone.
        self.assertTrue(after.thumbnail.startswith("https://image.eftlibrary.com/eftlibrary/"))
        self.assertEqual(after.update_time, before.update_time)
        self.assertEqual(Image.open(client.put_object.call_args.kwargs["data"]).size, (300, 200))
        client.reset_mock()
        self.assertEqual(run(self.sessions, client, backup, out=lambda _: None)["images"], 0)
        client.put_object.assert_not_called()
        restore(self.sessions, backup, out=lambda _: None)
        self.assertEqual(self.post().contents, self.contents)

    def test_new_and_edited_posts_store_pictures_on_the_image_server(self):
        body = {"title": "새 글", "category": "free", "contents": self.contents, "nickname": "회원"}
        with patch("api.community.service.object_storage_client") as storage, \
             patch("api.community.service.notify_after_commit"):
            url = self.client.post("/community/v3/create-posts", json=body).json()["data"]["url"]
            saved = self.post(int(url.split("-")[0]))
            self.assertEqual(saved.contents.count("/posts_image/inline_"), 2)
            self.assertEqual(storage.put_object.call_count, 2)
            self.client.post("/community/v3/update-post", json=body | {"id": "2", "slug": "two"})
            self.assertEqual(self.post(2).contents.count("/posts_image/inline_"), 2)
            storage.put_object.side_effect = RuntimeError
            self.client.post("/community/v3/update-post", json=body | {"id": "2", "slug": "two"})
            self.assertEqual(self.post(2).contents, self.contents)

    def test_oversized_inline_images_are_rejected(self):
        body = {"title": "새 글", "category": "free", "contents": self.contents, "nickname": "회원"}
        for limit in ("IMAGE_MAX_BYTES", "IMAGE_MAX_PIXELS"):
            with patch(f"api.community.inline_images.{limit}", 10), \
                 patch("api.community.service.object_storage_client") as storage:
                response = self.client.post("/community/v3/create-posts", json=body)
                self.assertEqual(response.status_code, 413)
                response = self.client.post("/community/v3/update-post", json=body | {"id": "2", "slug": "two"})
                self.assertEqual(response.status_code, 413)
                storage.put_object.assert_not_called()

    def test_storage_failure_keeps_the_post(self):
        client = Mock(put_object=Mock(side_effect=RuntimeError))
        with self.assertRaises(RuntimeError):
            run(self.sessions, client, self.root / "unused.gz", out=lambda _: None)
        self.assertEqual(self.post().contents, self.contents)
