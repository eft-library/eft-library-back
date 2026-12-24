"""Another member must never edit, delete or penalize through a direct API call."""
import importlib.util
import unittest
import unittest.mock

from sqlalchemy import text

from tests.lounge_fixture import LoungeFixture


@unittest.skipUnless(importlib.util.find_spec("pgserver"), "Install pgserver for isolated PostgreSQL tests")
class LoungePermissionTest(LoungeFixture):
    def deleted(self, table, row_id):
        return self.scalar(f"SELECT delete_by_user OR delete_by_admin FROM {table} WHERE id = :id", id=row_id)

    def test_login_is_required(self):
        for path, body in (
            ("/community/v3/delete-post-by-user", {"post_id": "1"}),
            ("/community/v3/delete-post-by-admin", {"post_id": "1"}),
            ("/comment/v3/delete-comment-by-user", {"comment_id": "c1"}),
            ("/comment/v3/delete-comment-by-admin", {"comment_id": "c1"}),
        ):
            with self.subTest(path=path), unittest.mock.patch(
                "api.user.util.verify_google_access_token", side_effect=__import__(
                    "util.auth", fromlist=["x"]).verify_google_access_token):
                self.assertEqual(self.post(path, body).status_code, 401)

    def test_only_author_deletes_own_post(self):
        path = "/community/v3/delete-post-by-user"
        response = self.post(path, {"post_id": "1"}, "other")
        self.assertEqual((response.status_code, response.json()["detail"]), (403, "POST_OWNER_REQUIRED"))
        self.assertFalse(self.deleted("community_posts", 1))
        self.assertEqual(self.post(path, {"post_id": "2"}, "other").status_code, 404)
        self.assertEqual(self.post(path, {"post_id": "1"}, "writer").json()["data"], {"result": 1})
        self.assertTrue(self.deleted("community_posts", 1))

    def test_only_admin_deletes_others_post(self):
        path = "/community/v3/delete-post-by-admin"
        for user in ("other", "writer", "plain", "unknown"):
            with self.subTest(user=user):
                self.assertEqual(self.post(path, {"post_id": "1"}, user).status_code, 403)
        self.assertFalse(self.deleted("community_posts", 1))
        self.assertEqual(self.post(path, {"post_id": "1"}, "admin").status_code, 200)
        self.assertTrue(self.deleted("community_posts", 1))

    def test_only_author_edits_and_deletes_own_comment(self):
        edit = {"comment_id": "c1", "contents": "바뀜"}
        for user in ("other", "admin"):
            response = self.post("/comment/v3/update-comment", edit, user)
            self.assertEqual((response.status_code, response.json()["detail"]), (403, "COMMENT_OWNER_REQUIRED"))
        self.assertEqual(self.scalar("SELECT contents FROM community_comments"), "댓글")
        self.assertEqual(self.post("/comment/v3/update-comment", edit, "writer").status_code, 200)
        self.assertEqual(self.scalar("SELECT contents FROM community_comments"), "바뀜")
        path = "/comment/v3/delete-comment-by-user"
        self.assertEqual(self.post(path, {"comment_id": "c1"}, "other").status_code, 403)
        self.assertEqual(self.post(path, {"comment_id": "none"}, "other").status_code, 404)
        self.assertFalse(self.deleted("community_comments", "c1"))
        self.assertEqual(self.post(path, {"comment_id": "c1"}, "writer").status_code, 200)
        self.assertTrue(self.deleted("community_comments", "c1"))

    def test_only_admin_deletes_others_comment(self):
        path = "/comment/v3/delete-comment-by-admin"
        self.assertEqual(self.post(path, {"comment_id": "c1"}, "other").status_code, 403)
        self.assertFalse(self.deleted("community_comments", "c1"))
        self.assertEqual(self.post(path, {"comment_id": "c1"}, "admin").status_code, 200)
        self.assertTrue(self.deleted("community_comments", "c1"))

    def test_deleted_contents_are_not_returned(self):
        detail = {"url": "1-post", "page_category": "", "compact": True}
        comments = {"post_id": "1", "page_num": 1, "issue_comment_id": ""}
        self.assertEqual(self.post("/community/v3/detail", detail).json()["data"]["post_detail"]["contents"], "<p>내용</p>")
        with self.engine.begin() as connection:
            connection.execute(text("UPDATE community_comments SET delete_by_user = true"))
            connection.execute(text("INSERT INTO community_comments_reactions(comment_id, email, reaction_type) "
                                    "SELECT 'c1', n::text, 1 FROM generate_series(1, 5) n"))
        data = self.post("/comment/v3/get-comments", comments).json()["data"]
        for row in data["comments"] + data["issue_comments"]:
            self.assertEqual((row["contents"], row["delete_by_user"]), ("", True))
        self.assertEqual(len(data["issue_comments"]), 1)
        self.assertEqual(self.post("/community/v3/delete-post-by-user", {"post_id": "1"}, "writer").status_code, 200)
        self.assertIsNone(self.post("/community/v3/detail", detail).json()["data"])

    def penalize(self, user):
        body = {"penalty": "7days", "user_id": self.public_id("writer"), "reason": "시험"}
        return self.post("/user/v3/penalty-user", body, user)

    def test_only_admin_penalizes(self):
        for user in ("other", "writer", "plain"):
            self.assertEqual(self.penalize(user).status_code, 403)
        self.assertEqual(self.scalar("SELECT count(*) FROM user_penalty"), 0)
        self.assertEqual(self.penalize("admin").status_code, 200)
        self.assertEqual(self.scalar("SELECT email FROM user_penalty"), "writer@example.test")

    def test_restricted_member_cannot_write_but_can_delete(self):
        self.assertEqual(self.penalize("admin").status_code, 200)
        post = {"title": "새 글", "category": "free", "contents": "<p>글</p>", "nickname": "글쓴이"}
        response = self.post("/community/v3/create-posts", post, "writer")
        self.assertEqual((response.status_code, response.json()["detail"]), (403, "USER_RESTRICTED"))
        comment = {"comment_id": "c1", "contents": "바뀜"}
        self.assertEqual(self.post("/comment/v3/update-comment", comment, "writer").status_code, 403)
        self.assertEqual(self.post("/community/v3/create-posts", post, "other").status_code, 200)
        self.assertEqual(self.post("/community/v3/delete-post-by-user", {"post_id": "1"}, "writer").status_code, 200)
        with self.engine.begin() as connection:
            connection.execute(text("UPDATE user_penalty SET end_time = now() - interval '1 minute'"))
        self.assertEqual(self.post("/community/v3/create-posts", post, "writer").status_code, 200)
