"""Run: .venv/bin/python -m unittest tests.test_live_map_party_v3 -v

HTTP/service integration uses isolated SQLite, never the configured application DB.
PostgreSQL row-lock concurrency still needs a dedicated PostgreSQL integration run.
"""
import unittest
import tempfile
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from api.live_map.chat.models import ChatBlock, ChatUser
from api.live_map.models import LiveMapFloor
from api.live_map.party.models import PartyDrawing, PartyMarker, PartyMember, PartyRoom
from api.live_map.party.router import router
from api.live_map.party.security import (
    PartyPassword, PartyRateLimiter, authenticate_party_user,
)
from api.map.models import Map
from api.user.user_res_models import User
from database import Database


class PartyApiFixture(unittest.TestCase):
    def create_database(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.engine = create_engine(
            f"sqlite:///{self.directory.name}/party-test.sqlite",
            connect_args={"check_same_thread": False},
        )
        tables = [model.__table__ for model in (
            Map, LiveMapFloor, User, PartyRoom, PartyMember, PartyMarker, PartyDrawing,
            ChatUser, ChatBlock,
        )]
        Database.Base.metadata.create_all(self.engine, tables=tables)
        # Match the partial indexes that require deliberate flush ordering on transfer.
        with self.engine.begin() as connection:
            connection.exec_driver_sql("""
                CREATE UNIQUE INDEX test_owner_v3 ON live_map_party_members(room_id)
                WHERE role = 'owner' AND status = 'joined'
            """)
            connection.exec_driver_sql("""
                CREATE UNIQUE INDEX test_color_v3 ON live_map_party_members(room_id, color)
                WHERE status = 'joined'
            """)
            connection.exec_driver_sql("""
                CREATE UNIQUE INDEX test_user_v3 ON live_map_party_members(room_id, user_email)
            """)
            connection.exec_driver_sql("""
                CREATE UNIQUE INDEX test_chat_user ON live_map_chat_users(user_email)
            """)

    def setUp(self):
        self.create_database()
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions.begin() as session:
            session.add_all([User(email=f"{user}@example.test", nickname=user) for user in (
                "owner", "member", "other", "outsider",
            )])
            session.add_all([
                Map(id="map-a", is_use=True),
                Map(id="map-child", parent_map_id="map-a", is_use=True),
                Map(id="map-b", is_use=True),
                Map(id="map-empty", is_use=True),
            ])
            session.add_all([
                LiveMapFloor(id="floor-a", map_id="map-a"),
                LiveMapFloor(id="floor-child", map_id="map-child"),
                LiveMapFloor(id="floor-b", map_id="map-b"),
            ])

        self.limiter = Mock(spec=PartyRateLimiter)
        self.session_patch = patch.object(Database, "SessionLocal", self.sessions)
        self.limiter_patch = patch(
            "api.live_map.party.service.get_party_rate_limiter", return_value=self.limiter,
        )
        self.session_patch.start()
        self.limiter_patch.start()
        self.publish_patch = patch("api.live_map.party.router.publish_party_change", return_value=True)
        self.publish_mock = self.publish_patch.start()
        self.addCleanup(self.publish_patch.stop)
        self.addCleanup(self.session_patch.stop)
        self.addCleanup(self.limiter_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.app = FastAPI()
        self.app.include_router(router, prefix="/live-map")

        def test_identity(request: Request):
            identity = request.headers.get("x-test-user")
            if identity is None:
                raise HTTPException(401, "LOGIN_REQUIRED")
            return f"{identity}@example.test"

        self.app.dependency_overrides[authenticate_party_user] = test_identity
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.base = "/live-map/v3/party/rooms"

    def request(self, method, path="", user="owner", **kwargs):
        headers = {} if user is None else {"x-test-user": user}
        return self.client.request(method, self.base + path, headers=headers, **kwargs)

    def create(self, user="owner", **changes):
        body = {"name": "우리 파티", "map_id": "map-a", "password": "secret-password"}
        body.update(changes)
        response = self.request("POST", user=user, json=body)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def join(self, room_id, user="member", password="secret-password"):
        return self.request("POST", f"/{room_id}/join", user=user, json={"password": password})

    def marker(self, room_id, user="owner", **changes):
        body = {"floor_id": "floor-a", "x": 12.5, "z": -47.25, "label": "집결"}
        body.update(changes)
        return self.request("POST", f"/{room_id}/markers", user=user, json=body)


class PartyApiTest(PartyApiFixture):
    def test_drawing_permissions_and_retries(self):
        room = self.create()
        room_id = room["room"]["id"]
        path = f"/{room_id}/drawings"
        self.join(room_id)
        stroke = {
            "id": str(uuid4()), "color": "#ef4444", "erase": False, "layer_id": "copy-1",
            "points": [{"lat": 1.25, "lng": -6}], "width": 4, "zoom": 0.5,
        }
        eraser = {**stroke, "id": str(uuid4()), "color": "#000", "erase": True, "width": 22}
        body = {"map_id": "map-b", "floor_id": "floor-b", "strokes": [stroke, eraser]}
        self.assertEqual(self.request("POST", path, user="outsider", json=body).status_code, 403)
        self.assertEqual(self.request("POST", path, json={**body, "floor_id": "floor-a"}).status_code, 422)
        for _ in range(2):
            self.assertEqual(self.request("POST", path, user="member", json=body).status_code, 201)
        self.assertEqual(self.request("POST", path, json=body).status_code, 409)
        drawings = self.join(room_id, user="other").json()["data"]["drawings"]
        self.assertEqual([s["id"] for s in drawings], [stroke["id"], eraser["id"]])
        self.assertEqual(drawings[1]["layer_id"], "copy-1")
        self.assertEqual(drawings[0]["created_by_member_id"], drawings[1]["created_by_member_id"])
        self.assertNotEqual(drawings[0]["created_by_member_id"], room["me"]["id"])
        stroke_path = f"{path}/{stroke['id']}"
        self.assertEqual(self.request("POST", f"/{room_id}/leave", user="other").status_code, 200)
        for user in ("outsider", "other"):
            self.assertEqual(self.request("DELETE", stroke_path, user=user).status_code, 403)
            self.assertEqual(self.request("DELETE", path, user=user).status_code, 403)
        self.assertEqual(self.request("DELETE", stroke_path).status_code, 200)
        remaining = self.request("GET", f"/{room_id}").json()["data"]["drawings"]
        self.assertEqual([s["id"] for s in remaining], [eraser["id"]])
        self.assertEqual(self.request("DELETE", path, user="member").status_code, 200)
        self.assertEqual(self.request("GET", f"/{room_id}").json()["data"]["drawings"], [])

    def test_marker_maps_create_update_and_snapshot(self):
        room_id = self.create()["room"]["id"]
        self.join(room_id)
        marker = self.marker(room_id, user="member", map_id="map-b", floor_id="floor-b")
        self.assertEqual(marker.status_code, 201)
        data = marker.json()["data"]
        self.assertEqual(data["map_id"], "map-b")
        self.assertEqual(self.request("GET", f"/{room_id}").json()["data"]["markers"][0]["map_id"], "map-b")
        path = f"/{room_id}/markers/{data['id']}"
        body = {"floor_id": "floor-b", "x": 3, "z": 4, "version": 1}
        updated = self.request("PUT", path, user="member", json=body)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["data"]["map_id"], "map-b")
        body.update(map_id="map-a", floor_id="floor-child", version=2)
        self.assertEqual(self.request("PUT", path, user="member", json=body).status_code, 200)
        self.assertEqual(self.marker(room_id, map_id="map-b", floor_id="floor-a").status_code, 422)
        self.assertEqual(self.marker(room_id, map_id="missing").status_code, 422)
        self.assertEqual(self.request("DELETE", path, user="member", params={"version": 3}).status_code, 200)
        self.assertEqual(self.request("GET", f"/{room_id}/markers").json()["data"], [])

    def test_public_list_and_private_snapshot(self):
        snapshot = self.create()
        room_id = snapshot["room"]["id"]
        listing = self.request("GET", user=None)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["data"]["rooms"][0]["member_count"], 1)
        for secret in ("password", "scrypt-v3", "@example.test", "user_email"):
            self.assertNotIn(secret, listing.text)
            self.assertNotIn(secret, str(snapshot))
        self.assertEqual(self.request("GET", f"/{room_id}", user=None).status_code, 401)
        self.assertEqual(self.request("GET", f"/{room_id}", user="outsider").status_code, 403)
        self.app.dependency_overrides.clear()
        self.assertEqual(self.request("GET", f"/{room_id}", user=None).status_code, 401)

    def test_public_room_description_and_visibility_changes(self):
        room = self.create(password=None, description=" 초보 환영 ")["room"]
        self.assertEqual((room["is_private"], room["description"]), (False, "초보 환영"))
        path = f"/{room['id']}"
        self.assertEqual(self.request("POST", path + "/join", user="member", json={}).status_code, 200)
        changed = self.request("PATCH", path, json={"password": "secret-password", "description": ""})
        self.assertEqual(changed.status_code, 200, changed.text)
        room = changed.json()["data"]["room"]
        self.assertEqual((room["is_private"], room["description"]), (True, None))
        denied = self.request("POST", path + "/join", user="other", json={})
        self.assertEqual(denied.json()["msg"], "INVALID_ROOM_PASSWORD")
        for body in ({"is_private": True}, {"is_private": False, "password": "secret-password"},
                     {"description": "가" * 81}):
            self.assertEqual(self.request("PATCH", path, json=body).status_code, 422)
        self.assertFalse(self.request("PATCH", path, json={"is_private": False}).json()["data"]["room"]["is_private"])
        self.request("PATCH", path, json={"is_locked": True})
        self.assertEqual(self.request("POST", path + "/join", user="other", json={}).json()["msg"], "ROOM_LOCKED")
        self.request("PATCH", path, json={"is_locked": False})
        self.assertEqual(self.request("POST", path + "/join", user="other", json={}).status_code, 200)

    def test_owner_block_prevents_joining(self):
        room_id = self.create(password=None)["room"]["id"]
        first = self.join(room_id).json()["data"]
        ids = {m["nickname"]: m["user_id"] for m in first["members"]}
        self.assertTrue(all(ids.values()))
        self.assertEqual(first["me"]["user_id"], ids["member"])
        self.assertNotIn("@example.test", str(first))

        def block(user, target):
            with self.sessions.begin() as session:
                session.add(ChatBlock(user_id=UUID(ids[user]), target_id=UUID(ids[target]),
                                      create_time=datetime.now(timezone.utc)))
        # A block made by someone who is not the owner does not close the room.
        block("member", "owner")
        self.request("POST", f"/{room_id}/leave", user="member")
        self.assertEqual(self.join(room_id).status_code, 200)
        # Blocking does not remove a current member, but prevents the next join.
        block("owner", "member")
        self.assertEqual(self.join(room_id).status_code, 200)
        self.request("POST", f"/{room_id}/leave", user="member")
        denied = self.join(room_id)
        self.assertEqual((denied.status_code, denied.json()["msg"]), (403, "ROOM_JOIN_UNAVAILABLE"))
        self.assertEqual(self.join(room_id, user="other").status_code, 200)

    def test_listing_order_and_rejoin_nickname(self):
        locked = self.create(name="잠긴 방")["room"]["id"]
        self.request("PATCH", f"/{locked}", json={"is_locked": True})
        older = self.create(name="먼저 만든 방")["room"]["id"]
        self.create(name="나중에 만든 방", user="other")
        self.create(name="가득 찬 방", max_members=1, user="outsider")
        names = [room["name"] for room in self.request("GET").json()["data"]["rooms"]]
        self.assertEqual(names, ["나중에 만든 방", "먼저 만든 방", "가득 찬 방", "잠긴 방"])
        self.join(older)
        self.request("POST", f"/{older}/leave", user="member")
        with self.sessions.begin() as session:
            session.get(User, "member@example.test").nickname = "새 닉네임"
        self.assertEqual(self.join(older).json()["data"]["me"]["nickname"], "새 닉네임")

    def test_registered_account_and_live_map_required(self):
        body = {"name": "방", "map_id": "map-a", "password": "secret-password"}
        self.assertEqual(self.request("POST", user="unknown", json=body).status_code, 403)
        for map_id in ("does-not-exist", "map-empty"):
            self.assertEqual(self.request("POST", json={**body, "map_id": map_id}).status_code, 422)
        self.assertEqual(self.request("GET").json()["data"]["total"], 0)

    def test_password_capacity_and_idempotent_join(self):
        room_id = self.create(max_members=2)["room"]["id"]
        self.assertEqual(self.join(room_id, password="wrong-password").status_code, 403)
        joined = self.join(room_id)
        self.assertEqual(joined.status_code, 200, joined.text)
        again = self.join(room_id)
        self.assertEqual(again.json()["data"]["me"]["id"], joined.json()["data"]["me"]["id"])
        self.assertEqual(again.json()["data"]["room"]["member_count"], 2)
        self.assertEqual(self.join(room_id, user="other").status_code, 409)

    def test_leave_rejoin_preserves_identity_and_marker_author(self):
        room_id = self.create()["room"]["id"]
        member_id = self.join(room_id).json()["data"]["me"]["id"]
        marker = self.marker(room_id, user="member")
        self.assertEqual(marker.status_code, 201)
        self.assertEqual(self.request("POST", f"/{room_id}/leave", user="member").status_code, 200)
        self.assertEqual(self.request("GET", f"/{room_id}/markers", user="member").status_code, 403)
        snapshot = self.join(room_id).json()["data"]
        self.assertEqual(snapshot["me"]["id"], member_id)
        self.assertEqual(snapshot["markers"][0]["created_by_member_id"], member_id)

    def test_owner_leave_transfers_then_last_leave_closes(self):
        room_id = self.create()["room"]["id"]
        member_id = self.join(room_id).json()["data"]["me"]["id"]
        left = self.request("POST", f"/{room_id}/leave")
        self.assertEqual(left.status_code, 200, left.text)
        self.assertEqual(left.json()["data"]["owner_member_id"], member_id)
        snapshot = self.request("GET", f"/{room_id}", user="member").json()["data"]
        self.assertEqual(snapshot["me"]["role"], "owner")
        self.assertTrue(self.request("POST", f"/{room_id}/leave", user="member").json()["data"]["closed"])
        self.assertEqual(self.request("GET").json()["data"]["total"], 0)
        self.assertEqual(self.join(room_id).status_code, 410)

    def test_transfer_releases_owner_unique_index(self):
        room_id = self.create()["room"]["id"]
        member_id = self.join(room_id).json()["data"]["me"]["id"]
        response = self.request("POST", f"/{room_id}/owner", json={"member_id": member_id})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["data"]["me"]["role"], "member")
        self.assertEqual(self.request("DELETE", f"/{room_id}").status_code, 403)
        self.assertEqual(self.request("DELETE", f"/{room_id}", user="member").status_code, 200)

    def test_unkick_owner_only_allows_reentry_without_joining(self):
        room_id = self.create()["room"]["id"]
        member_id = self.join(room_id).json()["data"]["me"]["id"]
        self.join(room_id, user="other")
        path = f"/{room_id}/members/{member_id}/kick"
        self.assertEqual(self.request("POST", path).status_code, 200)
        self.assertEqual(self.join(room_id).status_code, 403)
        for user, status in ((None, 401), ("member", 403), ("other", 403)):
            self.assertEqual(self.request("DELETE", path, user=user).status_code, status)
        response = self.request("DELETE", path)
        self.assertEqual(response.status_code, 200, response.text)
        snapshot = response.json()["data"]
        self.assertEqual(next(m for m in snapshot["members"] if m["id"] == member_id)["status"], "left")
        self.assertEqual(snapshot["room"]["member_count"], 2)
        self.assertEqual(self.request("GET", f"/{room_id}", user="member").status_code, 403)
        self.assertEqual(self.request("DELETE", path).status_code, 200)
        self.assertEqual(self.join(room_id, password="incorrect-password").status_code, 403)
        self.assertEqual(self.join(room_id).status_code, 200)
        self.assertEqual(self.request("DELETE", path).status_code, 409)
        other_room = self.create(user="outsider")["room"]["id"]
        self.assertEqual(self.request("DELETE", f"/{other_room}/members/{member_id}/kick", user="outsider").status_code, 404)

    def test_kick_revokes_read_write_and_reentry(self):
        room_id = self.create()["room"]["id"]
        member_id = self.join(room_id).json()["data"]["me"]["id"]
        response = self.request("POST", f"/{room_id}/members/{member_id}/kick")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.join(room_id).json()["msg"], "PARTY_MEMBER_KICKED")
        self.assertEqual(self.request("GET", f"/{room_id}", user="member").status_code, 403)
        self.assertEqual(self.marker(room_id, user="member").status_code, 403)

    def test_lock_password_change_and_capacity_floor(self):
        room_id = self.create()["room"]["id"]
        self.join(room_id)
        self.assertEqual(self.request("PATCH", f"/{room_id}", user="member", json={"name": "bad"}).status_code, 403)
        self.assertEqual(self.request("PATCH", f"/{room_id}", json={"max_members": 1}).status_code, 409)
        self.request("PATCH", f"/{room_id}", json={"is_locked": True})
        self.assertEqual(self.join(room_id, user="other").json()["msg"], "ROOM_LOCKED")
        self.assertEqual(self.request("GET", f"/{room_id}", user="member").status_code, 200)
        self.request("PATCH", f"/{room_id}", json={"is_locked": False, "password": "new-password"})
        self.assertEqual(self.join(room_id, user="other").json()["msg"], "INVALID_ROOM_PASSWORD")
        self.assertEqual(self.join(room_id, user="other", password="new-password").status_code, 200)

    def test_color_normalization_and_conflict(self):
        room_id = self.create()["room"]["id"]
        self.join(room_id)
        response = self.request("PATCH", f"/{room_id}/members/me", json={"color": "#aabbcc"})
        self.assertEqual(response.json()["data"]["color"], "#AABBCC")
        response = self.request("PATCH", f"/{room_id}/members/me", user="member", json={"color": "#aabbcc"})
        self.assertEqual(response.status_code, 409)

    def test_floor_membership_and_marker_permissions(self):
        room_id = self.create()["room"]["id"]
        self.join(room_id)
        self.join(room_id, user="other")
        self.assertEqual(self.marker(room_id, floor_id="floor-b").status_code, 422)
        marker = self.marker(room_id, user="member", floor_id="floor-child").json()["data"]
        marker_path = f"/{room_id}/markers/{marker['id']}"
        body = {"floor_id": "floor-a", "x": 1, "z": 2, "version": 1}
        self.assertEqual(self.request("PUT", marker_path, user="other", json=body).status_code, 403)
        updated = self.request("PUT", marker_path, json=body)
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["data"]["version"], 2)
        self.assertEqual(self.request("PUT", marker_path, user="member", json=body).status_code, 409)
        self.assertEqual(self.request("DELETE", marker_path, params={"version": 1}).status_code, 409)
        self.assertEqual(self.request("DELETE", marker_path, user="member", params={"version": 2}).status_code, 200)
        self.assertEqual(self.request("GET", f"/{room_id}/markers").json()["data"], [])

    def test_cross_room_targets_are_rejected(self):
        first = self.create()
        second = self.create(user="other")
        room_id = first["room"]["id"]
        other_id = second["room"]["id"]
        target_id = second["me"]["id"]
        marker_id = self.marker(other_id, user="other").json()["data"]["id"]
        self.assertEqual(self.request("POST", f"/{room_id}/owner", json={"member_id": target_id}).status_code, 404)
        self.assertEqual(self.request("POST", f"/{room_id}/members/{target_id}/kick").status_code, 404)
        self.assertEqual(self.request("DELETE", f"/{room_id}/markers/{marker_id}", params={"version": 1}).status_code, 404)

    def test_search_is_literal_and_paginated(self):
        self.create(name="100% 파티")
        self.create(name="1000 파티", map_id="map-b")
        listing = self.request("GET", params={"search": "%"}).json()["data"]
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["rooms"][0]["name"], "100% 파티")
        listing = self.request("GET", params={"limit": 1, "offset": 1}).json()["data"]
        self.assertEqual(listing["total"], 2)
        self.assertEqual(len(listing["rooms"]), 1)
        self.assertEqual(self.request("GET", params={"map_id": "map-b"}).json()["data"]["total"], 1)

    def test_validation_does_not_echo_password_or_allow_invalid_updates(self):
        secret = "a-private-password-that-must-not-be-echoed"
        body = {"name": " ", "map_id": "map-a", "password": secret}
        response = self.request("POST", json=body)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(secret, response.text)
        room_id = self.create()["room"]["id"]
        for body in ({}, {"password": None}, {"is_locked": None}, {"password": "    "}, {"max_members": 11}):
            self.assertEqual(self.request("PATCH", f"/{room_id}", json=body).status_code, 422)
        self.assertEqual(self.marker(room_id, x="NaN").status_code, 422)
        self.assertEqual(self.marker(room_id, z="Infinity").status_code, 422)
        self.assertEqual(self.request("GET", "/not-a-uuid").status_code, 422)

    def test_rate_limit_prevents_membership_and_preserves_retry_header(self):
        room_id = self.create()["room"]["id"]
        self.limiter.consume.side_effect = HTTPException(429, "TOO_MANY_ATTEMPTS", headers={"Retry-After": "60"})
        response = self.join(room_id)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "60")
        self.assertEqual(self.request("GET", f"/{room_id}").json()["data"]["room"]["member_count"], 1)

    def test_commit_failure_rolls_back_before_response(self):
        def reject_commit(session):
            raise OperationalError("sensitive SQL", {"password": "do-not-echo"}, Exception("offline"))

        event.listen(self.sessions, "before_commit", reject_commit)
        try:
            response = self.request("POST", json={"name": "방", "map_id": "map-a", "password": "secret-password"})
        finally:
            event.remove(self.sessions, "before_commit", reject_commit)
        self.assertEqual(response.status_code, 503, response.text)
        self.assertNotIn("do-not-echo", response.text)
        self.publish_mock.assert_not_called()
        with self.sessions() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(PartyRoom)), 0)
            self.assertEqual(session.scalar(select(func.count()).select_from(PartyMember)), 0)

    def test_openapi_and_missing_entities(self):
        schema = self.app.openapi()
        self.assertEqual(sum(hasattr(route, "methods") for route in router.routes), 18)
        drawings = self.base + "/{room_id}/drawings"
        self.assertIn("post", schema["paths"][drawings])
        self.assertIn("delete", schema["paths"][drawings])
        self.assertIn("delete", schema["paths"][drawings + "/{stroke_id}"])
        self.assertIn("requestBody", schema["paths"][self.base]["post"])
        self.assertEqual(self.request("GET", f"/{uuid4()}").status_code, 404)


class PartySecurityTest(unittest.TestCase):
    def test_password_hash_salt_and_verification(self):
        first = PartyPassword.hash("password-with-unicode-암호")
        second = PartyPassword.hash("password-with-unicode-암호")
        self.assertNotEqual(first, second)
        self.assertTrue(PartyPassword.verify("password-with-unicode-암호", first))
        self.assertFalse(PartyPassword.verify("incorrect", first))
        self.assertFalse(PartyPassword.verify("incorrect", "invalid-format"))

    def test_rate_limit_and_redis_outage(self):
        redis = Mock()
        limiter = PartyRateLimiter(redis)
        redis.eval.return_value = [6, 37]
        with self.assertRaises(HTTPException) as result:
            limiter.consume("user@example.test", "join:room", 5)
        self.assertEqual(result.exception.status_code, 429)
        self.assertEqual(result.exception.headers["Retry-After"], "37")
        self.assertNotIn("user@example.test", str(redis.eval.call_args))
        redis.eval.side_effect = RedisConnectionError("unavailable")
        with self.assertRaises(HTTPException) as result:
            limiter.consume("user@example.test", "join:room", 5)
        self.assertEqual(result.exception.status_code, 503)

    @patch.dict("os.environ", {"GOOGLE_TOKEN_INFO_URL": "https://auth.example.test/tokeninfo", "GOOGLE_CLIENT_IDS": "test-client"})
    @patch("api.live_map.party.security.requests.get")
    def test_authentication_rejects_invalid_token_and_times_out(self, get):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="private-token")
        get.return_value.status_code = 400
        with self.assertRaises(HTTPException) as result:
            authenticate_party_user(credentials)
        self.assertEqual(result.exception.status_code, 401)
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"email": "user@example.test", "aud": "test-client", "verified_email": "false"}
        with self.assertRaises(HTTPException) as result:
            authenticate_party_user(credentials)
        self.assertEqual(result.exception.status_code, 401)
        get.return_value.json.return_value = {"email": "user@example.test", "aud": "test-client", "verified_email": True}
        self.assertEqual(authenticate_party_user(credentials), "user@example.test")
        get.side_effect = requests.Timeout()
        with self.assertRaises(HTTPException) as result:
            authenticate_party_user(credentials)
        self.assertEqual(result.exception.status_code, 503)
        self.assertEqual(get.call_args.kwargs["timeout"], 5)


if __name__ == "__main__":
    unittest.main()
