"""Isolated PostgreSQL with the lounge tables. Never connects to a configured database."""
import re
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from api.comment.comment_router import router as comment_router
from api.community.community_router import router as community_router
from api.user.user_router import router as user_router
from database import Database

TABLES = (
    "user_info", "user_penalty", "user_block", "user_follows", "user_report", "user_notifications",
    "community_posts", "community_posts_views", "community_posts_reactions", "community_posts_bookmark",
    "community_posts_hot_issue", "community_comments", "community_comments_reactions",
    "comment_report", "post_report", "information",
)


def table_ddl(source: str, name: str) -> str:
    match = re.search(rf"create table if not exists {name}\s*\(.*?\n\s*\);", source, re.S | re.I)
    assert match is not None, name
    return match.group()


class LoungeFixture(TestCase):
    """Tokens are the local part of the address: ``Bearer writer`` is writer@example.test."""

    @classmethod
    def setUpClass(cls):
        import pgserver

        directory = tempfile.TemporaryDirectory(prefix="lounge-")
        cls.addClassCleanup(directory.cleanup)
        server = pgserver.get_server(Path(directory.name) / "postgres", cleanup_mode="delete")
        cls.addClassCleanup(server.cleanup)
        cls.engine = create_engine(server.get_uri())
        cls.addClassCleanup(cls.engine.dispose)
        cls.source = (Path(__file__).parents[1] / "platform_db.sql").read_text(encoding="utf-8")
        with cls.engine.begin() as connection:
            # The bundled PostgreSQL has no ltree extension. Paths are only stored here.
            connection.exec_driver_sql("CREATE DOMAIN ltree AS text")
            connection.exec_driver_sql(
                "CREATE FUNCTION nlevel(text) RETURNS int LANGUAGE sql AS "
                "$$ SELECT array_length(string_to_array($1, '.'), 1) $$")
            for name in TABLES:
                connection.exec_driver_sql(table_ddl(cls.source, name))
        cls.sessions = sessionmaker(cls.engine)

    def setUp(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("TRUNCATE " + ", ".join(TABLES) + " CASCADE")
            connection.execute(text("""
                INSERT INTO user_info(email, google_sub, nickname, is_admin) VALUES
                    ('writer@example.test', 's1', '글쓴이', false),
                    ('other@example.test', 's2', '다른회원', false),
                    ('admin@example.test', 's3', '운영', true),
                    ('plain@example.test', 's4', null, null)
            """))
            connection.execute(text("""
                INSERT INTO community_posts(id, slug, user_email, category, title, contents)
                VALUES (1, 'post', 'writer@example.test', 'free', '제목', '<p>내용</p>')
            """))
            connection.execute(text("INSERT INTO community_posts_views(post_id, view_count) VALUES (1, 1)"))
            connection.execute(text("""
                INSERT INTO community_comments(id, post_id, path, user_email, contents)
                VALUES ('c1', 1, 'c1', 'writer@example.test', '댓글')
            """))
        self.start(patch.object(Database, "SessionLocal", self.sessions))
        self.start(patch("api.user.util.verify_google_access_token",
                         side_effect=lambda token: f"{token}@example.test"))
        self.notifications = [
            self.start(patch(f"api.{name}.service.notify_after_commit")) for name in ("comment", "community", "user")]
        app = FastAPI()
        app.include_router(user_router, prefix="/user")
        app.include_router(community_router, prefix="/community")
        app.include_router(comment_router, prefix="/comment")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def post(self, path, body, user=None):
        headers = {"Authorization": f"Bearer {user}"} if user else {}
        return self.client.post(path, json=body, headers=headers)

    def get(self, path, user=None, **params):
        headers = {"Authorization": f"Bearer {user}"} if user else {}
        return self.client.get(path, params=params, headers=headers)

    def public_id(self, user):
        return str(self.scalar("SELECT public_id FROM user_info WHERE email = :email", email=f"{user}@example.test"))

    def scalar(self, sql, **params):
        with self.engine.begin() as connection:
            return connection.execute(text(sql), params).scalar()
