"""Account emails never leave the server; members are addressed by a random public id."""
import importlib.util
import json
import re
import unittest
import unittest.mock
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text

from api.home.query import HomeQuery
from api.user.public_identity import drop_emails
from tests.lounge_fixture import LoungeFixture

DETAIL = {"url": "1-post", "page_category": "", "compact": True}
COMMENTS = {"post_id": "1", "page_num": 1, "issue_comment_id": ""}


@unittest.skipUnless(importlib.util.find_spec("pgserver"), "Install pgserver for isolated PostgreSQL tests")
class LoungePrivacyTest(LoungeFixture):
    def setUp(self):
        super().setUp()
        with self.engine.begin() as connection:
            # A comment thread by a member without a nickname, liked enough to become an issue comment.
            connection.execute(text("""
                INSERT INTO community_comments(id, parent_id, post_id, path, user_email, contents)
                VALUES ('c2', 'c1', 1, 'c1.c2', 'plain@example.test', '답글')"""))
            connection.execute(text("""
                INSERT INTO community_comments_reactions(comment_id, email, reaction_type)
                SELECT id, 'user' || n || '@example.test', 1 FROM community_comments, generate_series(1, 6) n"""))
            connection.execute(text("""
                INSERT INTO community_posts(id, slug, user_email, category, title, contents)
                VALUES (2, 'second', 'plain@example.test', 'free', '둘째', '<p>둘</p>')"""))
            connection.execute(text("""
                INSERT INTO community_posts_reactions(post_id, user_email, reaction_type)
                SELECT 1, 'user' || n || '@example.test', 1 FROM generate_series(1, 20) n"""))
            connection.execute(text("""
                INSERT INTO community_posts_bookmark(email, post_id) VALUES ('other@example.test', 1)"""))
            connection.execute(text("""
                INSERT INTO user_notifications(email, noti_type, payload) VALUES
                ('other@example.test', 'create_post', CAST(:payload AS jsonb))"""),
                {"payload": json.dumps({"author_email": "writer@example.test", "author_nickname": "글쓴이"})})

    def assert_no_email(self, response, own=None):
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNotNone(response.json()["data"], response.text)
        found = set(re.findall(r"[\w.+-]+@[\w-]+\.\w+", response.text)) - {own}
        self.assertEqual(found, set())
        return response.json()["data"]

    def test_public_and_member_pages_do_not_expose_emails(self):
        for user in (None, "other"):
            for category in ("all", "free", "issue"):
                self.assert_no_email(self.get(f"/community/v3/get/{category}", user, page_num=1))
            for search_type, word in (("title", "제목"), ("comment", "댓글"), ("author", "글쓴이"), ("all", "제목")):
                for preview in (False, True):
                    data = self.assert_no_email(self.get("/community/v3/search", user, page_num=1, word=word,
                                                         search_type=search_type, preview=preview))
                    self.assertGreater(data["total_count"], 0, search_type)
            self.assert_no_email(self.get("/community/v3/side-post", user))
            self.assert_no_email(self.post("/community/v3/detail", DETAIL, user))
            self.assert_no_email(self.post("/community/v3/detail", DETAIL | {"compact": False}, user))
            self.assert_no_email(self.post("/community/v3/detail-meta-data", DETAIL, user))
            data = self.assert_no_email(self.post("/comment/v3/get-comments", COMMENTS, user))
            self.assertEqual([row["nickname"] for row in data["comments"]], ["글쓴이", None])
            self.assertEqual(data["comments"][0]["user_id"], self.public_id("writer"))
            self.assertEqual(len(data["issue_comments"]), 2)
        self.assertNotIn("email", HomeQuery.home_posts_sql())

    def test_my_page_exposes_only_own_email(self):
        writer, other = self.public_id("writer"), "other@example.test"
        self.assertEqual(self.post("/user/v3/block-user", {"blocked_id": self.public_id("plain"), "reason": "x"},
                                   "other").json()["data"]["result"][0]["blocked_id"], self.public_id("plain"))
        self.post("/community/v3/follow-user", {"following_id": writer, "nickname": "글쓴이"}, "other")
        self.post("/comment/v3/insert-parent-comment",
                  {"post_id": "1", "contents": "새 댓글", "nickname": "n", "slug": "post", "title": "제목"}, "other")
        info = self.assert_no_email(self.get("/user/v3/user-info", "other"), other)
        self.assertEqual((info["email"], info["user_id"]), (other, self.public_id("other")))
        self.assertEqual(info["user_blocks"][0]["blocked_id"], self.public_id("plain"))
        for name in ("info", "default"):
            self.assert_no_email(self.get(f"/user/v3/my-page/{name}", "other"), other)
        for name in ("posts", "comments", "bookmarks", "blocks", "follow", "notification"):
            data = self.assert_no_email(self.get(f"/user/v3/my-page/{name}", "other", page_num=1))
            if name != "posts":
                self.assertGreater(data["total_count"], 0, name)
        self.assertEqual(self.get("/user/v3/my-page/follow", "other", page_num=1).json()["data"]["follow"][0]
                         ["follower_id"], writer)
        own = self.assert_no_email(self.post("/community/v3/get-update-post-detail", {"post_id": "1"}, "writer"))
        self.assertEqual((own["id"], own["contents"]), ("1", "<p>내용</p>"))

    def test_viewer_comes_from_token_not_from_body(self):
        like = {"post_id": "1"}
        self.post("/community/v3/like-post", like, "other")
        claimed = DETAIL | {"user_email": "other@example.test"}
        self.assertEqual(self.post("/community/v3/detail-meta-data", claimed).json()["data"]["is_like"], -1)
        self.assertEqual(self.post("/community/v3/detail-meta-data", DETAIL, "other").json()["data"]["is_like"], 1)
        with unittest.mock.patch("api.user.util.verify_google_access_token",
                                 side_effect=__import__("fastapi").HTTPException(401, "INVALID_TOKEN")):
            self.assertEqual(self.post("/community/v3/detail", DETAIL, "stale").status_code, 200)

    def test_requests_resolve_public_ids(self):
        writer = self.public_id("writer")
        check = {"following_id": writer}
        self.assertEqual(self.post("/community/v3/check-follow", check, "other").json()["data"]["is_follow"], 0)
        follow = {"following_id": writer, "nickname": "글쓴이"}
        self.assertEqual(self.post("/community/v3/follow-user", follow, "other").status_code, 200)
        self.assertEqual(self.scalar("SELECT follower_email FROM user_follows"), "writer@example.test")
        self.assertEqual(self.post("/community/v3/check-follow", check, "other").json()["data"]["is_follow"], 1)
        block = {"blocked_id": writer, "reason": ""}
        self.post("/user/v3/block-user", block, "other")
        self.assertEqual(self.scalar("SELECT target_email FROM user_block"), "writer@example.test")
        self.assertEqual(self.post("/user/v3/unblock-user", block, "other").json()["data"]["result"], [])
        reason = {"reason_type": "1", "reason": "x"}
        self.post("/user/v3/report-user", reason | {"reported_id": writer}, "other")
        self.post("/community/v3/report-post", reason | {"post_id": "1"}, "other")
        self.post("/comment/v3/report-comment", reason | {"comment_id": "c2"}, "other")
        self.assertEqual(self.scalar("SELECT target_email FROM user_report"), "writer@example.test")
        self.assertEqual(self.scalar("SELECT target_email FROM post_report"), "writer@example.test")
        self.assertEqual(self.scalar("SELECT target_email FROM comment_report"), "plain@example.test")
        for value in (str(uuid4()), "writer@example.test", ""):
            response = self.post("/user/v3/block-user", {"blocked_id": value, "reason": ""}, "other")
            self.assertEqual(response.status_code, 404)

    def test_comment_notification_uses_real_post_author(self):
        body = {"post_id": "1", "contents": "댓글", "nickname": "n", "slug": "post", "title": "제목"}
        notify = self.notifications[0]
        self.post("/comment/v3/insert-parent-comment", body, "writer")
        notify.assert_not_called()
        self.post("/comment/v3/insert-parent-comment", body, "other")
        notify.assert_called_once()

    def test_migration_is_repeatable(self):
        migration = (Path(__file__).parents[1] / "sql/migrations/20261223_user_public_id.sql").read_text(encoding="utf-8")
        before = self.public_id("writer")
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(migration)
            self.assertEqual(self.public_id("writer"), before)
            connection.exec_driver_sql("ALTER TABLE user_info DROP COLUMN public_id")
            connection.exec_driver_sql(migration)
        self.assertEqual(self.scalar("SELECT count(DISTINCT public_id) FROM user_info"), 4)


class SocketPayloadTest(unittest.TestCase):
    def test_emails_are_removed_from_socket_messages(self):
        value = [{"noti_type": "follow_user", "follower_email": "a@example.test",
                  "payload": {"author_email": "b@example.test", "author_nickname": "n"}}]
        self.assertEqual(drop_emails(value), [{"noti_type": "follow_user", "payload": {"author_nickname": "n"}}])
