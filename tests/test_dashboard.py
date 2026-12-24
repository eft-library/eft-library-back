"""Same numbers as before, but through the time index and for a bounded period."""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from api.dashboard.dashboard_router import router
from database import Database

ROOT = Path(__file__).parents[1]


@unittest.skipUnless(importlib.util.find_spec("pgserver"), "Install pgserver for isolated PostgreSQL tests")
class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pgserver
        directory = tempfile.TemporaryDirectory(prefix="dashboard-")
        cls.addClassCleanup(directory.cleanup)
        server = pgserver.get_server(Path(directory.name) / "postgres", cleanup_mode="delete")
        cls.addClassCleanup(server.cleanup)
        cls.engine = create_engine(server.get_uri())
        cls.addClassCleanup(cls.engine.dispose)
        source = (ROOT / "platform_db.sql").read_text(encoding="utf-8")
        with cls.engine.begin() as connection:
            for name in ("user_info", "user_footprint", "health_check", "response_time"):
                match = re.search(rf"create table if not exists {name}\s*\(.*?\n\s*\);", source, re.S | re.I)
                connection.exec_driver_sql(match.group())
            connection.exec_driver_sql("CREATE INDEX idx_test_time ON user_footprint(request_time DESC)")
            # One request on each side of both KST day boundaries, then a long history.
            connection.execute(text("""
                INSERT INTO user_footprint(url, request_type, request_time) VALUES
                    ('/a', 'GET', '2026-12-01 23:59:59+09'), ('/a', 'GET', '2026-12-02 00:00:00+09'),
                    ('/b', 'GET', '2026-12-03 23:59:58+09'), ('/b', 'GET', '2026-12-04 00:00:00+09')"""))
            connection.execute(text("""
                INSERT INTO user_footprint(url, request_type, request_time)
                SELECT '/old', 'GET', timestamptz '2025-01-01' + n * interval '1 minute' FROM generate_series(1, 50000) n"""))
            connection.execute(text("""
                INSERT INTO user_info(email, attendance_time, is_admin) VALUES
                    ('admin@example.test', '2026-12-02 08:00+09', true),
                    ('member@example.test', '2026-12-01 08:00+09', false)"""))
        with cls.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("ANALYZE user_footprint")

    def setUp(self):
        for patcher in (patch.object(Database, "SessionLocal", sessionmaker(self.engine)),
                        patch("api.user.util.verify_google_access_token",
                              side_effect=lambda token: f"{token}@example.test")):
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app, headers={"Authorization": "Bearer admin"})
        self.addCleanup(self.client.close)

    def get(self, start, end):
        return self.client.get("/v3/analysis", params={"start_date": start, "end_date": end})

    def test_korean_day_boundaries(self):
        for start, end in (("2026-12-02 00:00:00", "2026-12-03 23:59:59"),
                           ("2026-12-01T15:00:00Z", "2026-12-03T14:59:59Z")):
            data = self.get(start, end).json()["data"]
            self.assertEqual(data["total_request"], {"current_requests": 2})
            self.assertEqual(data["active_user"], {"active_user": 1})
            self.assertEqual([row["time"] for row in data["time_distribution"]],
                             ["2026-12-02 00:00", "2026-12-03 23:45"])
            self.assertEqual({row["url"] for row in data["endpoint"]}, {"/a", "/b"})

    def test_only_administrators_can_read(self):
        for token, status in (("member", 403), ("stranger", 403), ("admin", 200)):
            response = self.client.get("/v3/analysis", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(response.status_code, status, token)
        del self.client.headers["Authorization"]
        self.assertEqual(self.client.get("/v3/analysis").status_code, 401)

    def test_period_is_bounded(self):
        for start, end in (("2026-01-01", "2026-12-31"), ("2026-12-02", "2026-12-01")):
            self.assertEqual(self.get(start, end).status_code, 400)
        self.assertEqual(self.get("2026-12-01 00:00:00", "2026-12-31 23:59:59").status_code, 200)
        self.assertEqual(self.client.get("/v3/analysis").status_code, 200)

    def test_time_index_is_used(self):
        from api.dashboard.query import DashboardQuery
        with self.engine.connect() as connection:
            plan = "\n".join(connection.scalars(text("EXPLAIN " + DashboardQuery.get_psql_total_count()), {
                "start_date": "2026-12-02 00:00+09", "end_date": "2026-12-03 00:00+09"}))
        self.assertIn("idx_test_time", plan)
