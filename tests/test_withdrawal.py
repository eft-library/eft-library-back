"""Leaving the service removes personal data and always works, also after party use."""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from api.user.user_router import router
from database import Database

ROOT = Path(__file__).parents[1]
TABLES = (
    "user_info", "user_penalty", "user_roadmap", "user_hideout", "user_progress_item", "user_kord_breach_preset",
    "user_kord_breach_preset_modifier", "user_location_request", "where_am_i_raid_state_events",
    "user_notifications", "user_follows", "user_block", "user_report", "comment_report", "post_report",
    "community_posts", "community_posts_reactions", "community_posts_bookmark", "community_comments",
    "community_comments_reactions", "maps", "live_map_floors", "live_map_party_rooms", "live_map_party_members",
    "live_map_party_markers", "live_map_party_drawings", "live_map_chat_users",
)
EMAIL = "leaver@example.test"


@unittest.skipUnless(importlib.util.find_spec("pgserver"), "Install pgserver for isolated PostgreSQL tests")
class WithdrawalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pgserver
        directory = tempfile.TemporaryDirectory(prefix="withdrawal-")
        cls.addClassCleanup(directory.cleanup)
        server = pgserver.get_server(Path(directory.name) / "postgres", cleanup_mode="delete")
        cls.addClassCleanup(server.cleanup)
        cls.engine = create_engine(server.get_uri())
        cls.addClassCleanup(cls.engine.dispose)
        source = (ROOT / "platform_db.sql").read_text(encoding="utf-8")
        with cls.engine.begin() as connection:
            connection.exec_driver_sql("CREATE DOMAIN ltree AS text")
            for name in TABLES:
                match = re.search(rf"create table if not exists {name}\s*\(.*?\n\s*\);", source, re.S | re.I)
                assert match is not None, name
                connection.exec_driver_sql(match.group())

    def setUp(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("TRUNCATE " + ", ".join(TABLES) + " CASCADE")
            connection.execute(text("""
                INSERT INTO user_info(email, nickname) VALUES (:email, '떠나는회원'), ('stay@example.test', '남는회원')
            """), {"email": EMAIL})
        for patcher in (
            patch.object(Database, "SessionLocal", sessionmaker(self.engine)),
            patch("api.user.util.verify_google_access_token", side_effect=lambda token: f"{token}@example.test"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def run_sql(self, *statements, **params):
        with self.engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement), params)

    def scalar(self, sql, **params):
        with self.engine.begin() as connection:
            return connection.execute(text(sql), params).scalar()

    def withdraw(self, method="POST"):
        return self.client.request(method, "/v3/delete", headers={"Authorization": "Bearer leaver"})

    def party(self, *members, closed=False):
        """members: (email, role, status) in joining order."""
        room, ids = uuid4(), []
        self.run_sql("INSERT INTO maps(id) VALUES ('map') ON CONFLICT DO NOTHING",
                     "INSERT INTO live_map_floors(id, map_id) VALUES ('floor', 'map') ON CONFLICT DO NOTHING")
        self.run_sql("INSERT INTO live_map_party_rooms(id, name, map_id, password_hash, max_members, closed_at) "
                     "VALUES (:room, '방', 'map', 'x', 5, CASE WHEN :closed THEN now() END)", room=room, closed=closed)
        for number, (email, role, status) in enumerate(members):
            ids.append(uuid4())
            self.run_sql("""
                INSERT INTO live_map_party_members(id, room_id, user_email, nickname, color, role, status, joined_at, left_at)
                VALUES (:id, :room, :email, 'n', :color, :role, :status, now() - interval '1 hour' + :n * interval '1 minute',
                        CASE WHEN :status = 'joined' THEN NULL ELSE now() END)
                """, id=ids[-1], room=room, email=email, color=f"#00000{number}", role=role, status=status, n=number)
            self.run_sql("""
                INSERT INTO live_map_party_markers(id, room_id, created_by_member_id, map_id, floor_id, x, z)
                VALUES (:id, :room, :member, 'map', 'floor', 1, 1)""", id=uuid4(), room=room, member=ids[-1])
        return room, ids

    def test_party_history_does_not_block_withdrawal(self):
        self.party((EMAIL, "member", "left"), ("stay@example.test", "member", "left"), closed=True)
        self.assertEqual(self.withdraw().json()["data"], True)
        self.assertEqual(self.scalar("SELECT count(*) FROM user_info WHERE email = :email", email=EMAIL), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM live_map_party_members"), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM live_map_party_markers"), 1)

    def test_open_parties_are_handed_over_or_closed(self):
        shared, ids = self.party((EMAIL, "owner", "joined"), ("stay@example.test", "member", "joined"))
        alone, _ = self.party((EMAIL, "owner", "joined"))
        self.assertEqual(self.withdraw().json()["data"], True)
        self.assertEqual(self.scalar("SELECT role FROM live_map_party_members WHERE id = :id", id=ids[1]), "owner")
        self.assertIsNone(self.scalar("SELECT closed_at FROM live_map_party_rooms WHERE id = :id", id=shared))
        self.assertIsNotNone(self.scalar("SELECT closed_at FROM live_map_party_rooms WHERE id = :id", id=alone))

    def test_no_trace_of_the_address_remains(self):
        self.run_sql(
            "INSERT INTO user_roadmap(email) VALUES (:email)",
            "INSERT INTO user_kord_breach_preset(email, slot_no) VALUES (:email, 1)",
            "INSERT INTO user_kord_breach_preset_modifier(email, slot_no, modifier_id) VALUES (:email, 1, 'm')",
            "INSERT INTO user_location_request(email, location) VALUES (:email, 'x'), ('stay@example.test', 'x')",
            "INSERT INTO user_notifications(email, noti_type, payload) VALUES (:email, 't', '{}')",
            "INSERT INTO user_notifications(email, noti_type, payload) VALUES ('stay@example.test', 't', "
            "jsonb_build_object('author_email', CAST(:email AS text), 'title', '제목'))",
            "INSERT INTO user_follows(follower_email, following_email) VALUES (:email, 'stay@example.test'), ('stay@example.test', :email)",
            "INSERT INTO user_block(request_email, target_email) VALUES ('stay@example.test', :email)",
            "INSERT INTO user_report(request_email, target_email) VALUES ('stay@example.test', :email)",
            "INSERT INTO community_posts(id, user_email, title) VALUES (1, :email, '글')",
            "INSERT INTO community_posts_reactions(post_id, user_email, reaction_type) VALUES (1, :email, 1)",
            "INSERT INTO community_posts_bookmark(post_id, email) VALUES (1, :email)",
            "INSERT INTO community_comments(id, post_id, user_email, contents) VALUES ('c', 1, :email, '댓글')",
            "INSERT INTO community_comments_reactions(comment_id, email, reaction_type) VALUES ('c', :email, 1)",
            "INSERT INTO live_map_chat_users(id, user_email) VALUES (gen_random_uuid(), :email)",
            "INSERT INTO user_penalty(email, end_time) VALUES (:email, now() - interval '1 day')",
            email=EMAIL)
        self.assertEqual(self.withdraw().json()["data"], True)
        for table in TABLES:
            found = self.scalar(f"SELECT count(*) FROM {table} t WHERE t::text LIKE '%' || :email || '%'", email=EMAIL)
            self.assertEqual(found, 0, table)
        self.assertEqual(self.scalar("SELECT count(*) FROM user_location_request"), 1)
        self.assertEqual(self.scalar("SELECT payload->>'title' FROM user_notifications"), "제목")
        author = self.scalar("SELECT user_email FROM community_posts")
        self.assertRegex(author, r"^withdrawn:[0-9a-f-]{36}$")
        self.assertEqual(self.scalar("SELECT user_email FROM community_comments"), author)
        self.assertEqual(self.scalar("SELECT count(*) FROM community_posts_reactions"), 1)

    def test_active_penalty_survives_rejoining(self):
        self.run_sql("INSERT INTO user_penalty(email, end_time) VALUES (:email, now() + interval '1 day'), (:email, NULL)",
                     email=EMAIL)
        self.assertEqual(self.withdraw().json()["data"], True)
        self.assertEqual(self.scalar("SELECT count(*) FROM user_penalty"), 2)

    def test_failure_is_reported_and_nothing_is_half_deleted(self):
        self.run_sql("INSERT INTO user_roadmap(email) VALUES (:email)", email=EMAIL)
        with patch("api.user.withdrawal.DETACH", ("SELECT 1/0",)):
            response = self.withdraw().json()
        self.assertEqual((response["data"], response["msg"] == "OK"), (None, False))
        self.assertEqual(self.scalar("SELECT count(*) FROM user_roadmap"), 1)
        self.assertEqual(self.withdraw("GET").json()["data"], True)

    def test_leftovers_script_removes_only_unknown_members(self):
        self.run_sql("INSERT INTO user_location_request(email) VALUES ('gone@example.test'), ('stay@example.test')",
                     "INSERT INTO user_roadmap(email) VALUES ('gone@example.test'), ('stay@example.test')")
        script = (ROOT / "sql/maintenance/delete_withdrawn_leftovers.sql").read_text(encoding="utf-8")
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(script)
        for table in ("user_location_request", "user_roadmap"):
            self.assertEqual(self.scalar(f"SELECT string_agg(email, ',') FROM {table}"), "stay@example.test")
