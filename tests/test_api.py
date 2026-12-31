import os
import tempfile
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from database import Base, get_db
from main import app


class JobTrackerAPITestCase(unittest.TestCase):
    """End-to-end tests for authentication, application CRUD, filtering, and stats."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.temp_dir.name, "test_job_tracker.db")
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        self.TestingSessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _register_and_login(self, username: str, password: str = "secret123") -> dict[str, str]:
        reg_resp = self.client.post(
            "/register",
            json={"username": username, "password": password},
        )
        self.assertEqual(reg_resp.status_code, 201)

        login_resp = self.client.post(
            "/login",
            json={"username": username, "password": password},
        )
        self.assertEqual(login_resp.status_code, 200)
        token = login_resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_register_and_login_flow(self) -> None:
        resp = self.client.post(
            "/register",
            json={"username": "alice", "password": "mypassword"},
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["username"], "alice")
        self.assertIn("id", data)
        self.assertNotIn("password", data)

        # Duplicate registration fails
        dup = self.client.post(
            "/register",
            json={"username": "alice", "password": "mypassword"},
        )
        self.assertEqual(dup.status_code, 400)

        # Login succeeds
        login_ok = self.client.post(
            "/login",
            json={"username": "alice", "password": "mypassword"},
        )
        self.assertEqual(login_ok.status_code, 200)
        self.assertEqual(login_ok.json()["token_type"], "bearer")
        self.assertTrue(login_ok.json()["access_token"])

        # Wrong password fails
        login_bad = self.client.post(
            "/login",
            json={"username": "alice", "password": "wrongpassword"},
        )
        self.assertEqual(login_bad.status_code, 401)

    def test_protected_routes_require_valid_jwt(self) -> None:
        for method, path in [
            ("GET", "/applications"),
            ("POST", "/applications"),
            ("GET", "/applications/1"),
            ("PUT", "/applications/1"),
            ("DELETE", "/applications/1"),
            ("GET", "/stats"),
        ]:
            resp = self.client.request(method, path)
            self.assertEqual(resp.status_code, 401)

        bad_token = self.client.get(
            "/applications",
            headers={"Authorization": "Bearer not.a.real.jwt"},
        )
        self.assertEqual(bad_token.status_code, 401)

    def test_application_crud_and_user_isolation(self) -> None:
        alice_headers = self._register_and_login("alice")
        bob_headers = self._register_and_login("bob")

        # Create application for Alice
        create_resp = self.client.post(
            "/applications",
            headers=alice_headers,
            json={
                "company": "TechCorp",
                "role": "Backend Engineer",
                "job_link": "https://techcorp.example/jobs/1",
                "notes": "Initial application",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        created = create_resp.json()
        app_id = created["id"]
        self.assertEqual(created["status"], "applied")
        self.assertEqual(created["company"], "TechCorp")

        # Bob cannot see, fetch, update, or delete Alice's application
        bob_list = self.client.get("/applications", headers=bob_headers)
        self.assertEqual(bob_list.status_code, 200)
        self.assertEqual(bob_list.json(), [])

        self.assertEqual(
            self.client.get(f"/applications/{app_id}", headers=bob_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.put(
                f"/applications/{app_id}",
                headers=bob_headers,
                json={"status": "offer"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/applications/{app_id}", headers=bob_headers).status_code,
            404,
        )

        # Alice reads and updates status applied -> interview -> offer
        get_resp = self.client.get(f"/applications/{app_id}", headers=alice_headers)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["role"], "Backend Engineer")

        update_resp = self.client.put(
            f"/applications/{app_id}",
            headers=alice_headers,
            json={"status": "interview", "notes": "Phone screen booked"},
        )
        self.assertEqual(update_resp.status_code, 200)
        self.assertEqual(update_resp.json()["status"], "interview")
        self.assertEqual(update_resp.json()["notes"], "Phone screen booked")
        self.assertEqual(update_resp.json()["company"], "TechCorp")

        # Reject null on non-nullable field
        bad_update = self.client.put(
            f"/applications/{app_id}",
            headers=alice_headers,
            json={"company": None},
        )
        self.assertEqual(bad_update.status_code, 422)

        # Allow clearing nullable field
        clear_notes = self.client.put(
            f"/applications/{app_id}",
            headers=alice_headers,
            json={"notes": None},
        )
        self.assertEqual(clear_notes.status_code, 200)
        self.assertIsNone(clear_notes.json()["notes"])

        # Alice deletes application
        del_resp = self.client.delete(f"/applications/{app_id}", headers=alice_headers)
        self.assertEqual(del_resp.status_code, 204)
        self.assertEqual(
            self.client.get(f"/applications/{app_id}", headers=alice_headers).status_code,
            404,
        )

    def test_filter_by_status_and_search_by_company(self) -> None:
        headers = self._register_and_login("alice")

        samples = [
            {"company": "TechCorp", "role": "Python Dev", "status": "interview"},
            {"company": "FinTech Labs", "role": "API Engineer", "status": "applied"},
            {"company": "TechNova", "role": "Platform Engineer", "status": "interview"},
            {"company": "CloudNine", "role": "SRE", "status": "offer"},
        ]
        for item in samples:
            resp = self.client.post("/applications", headers=headers, json=item)
            self.assertEqual(resp.status_code, 201)

        # Status filter
        interviews = self.client.get("/applications?status=interview", headers=headers)
        self.assertEqual(interviews.status_code, 200)
        self.assertEqual(len(interviews.json()), 2)

        # Partial case-insensitive company search
        tech_matches = self.client.get("/applications?company=tech", headers=headers)
        self.assertEqual(tech_matches.status_code, 200)
        self.assertEqual(
            {item["company"] for item in tech_matches.json()},
            {"TechCorp", "FinTech Labs", "TechNova"},
        )

        # Combined status + company filter
        combined = self.client.get(
            "/applications?status=interview&company=tech",
            headers=headers,
        )
        self.assertEqual(combined.status_code, 200)
        self.assertEqual(
            {item["company"] for item in combined.json()},
            {"TechCorp", "TechNova"},
        )

        # Invalid status query rejected
        bad_status = self.client.get("/applications?status=ghosted", headers=headers)
        self.assertEqual(bad_status.status_code, 422)

    def test_stats_endpoint_counts_per_status(self) -> None:
        alice_headers = self._register_and_login("alice")
        bob_headers = self._register_and_login("bob")

        # Empty stats
        empty_stats = self.client.get("/stats", headers=alice_headers)
        self.assertEqual(empty_stats.status_code, 200)
        self.assertEqual(
            empty_stats.json(),
            {"total": 0, "applied": 0, "interview": 0, "offer": 0, "rejected": 0},
        )

        alice_apps = [
            ("Acme", "applied"),
            ("Beta", "applied"),
            ("Gamma", "interview"),
            ("Delta", "interview"),
            ("Epsilon", "offer"),
        ]
        for company, app_status in alice_apps:
            resp = self.client.post(
                "/applications",
                headers=alice_headers,
                json={"company": company, "role": "Backend Dev", "status": app_status},
            )
            self.assertEqual(resp.status_code, 201)

        # Bob adds rejected application; must not affect Alice's stats
        bob_resp = self.client.post(
            "/applications",
            headers=bob_headers,
            json={"company": "OtherCo", "role": "Dev", "status": "rejected"},
        )
        self.assertEqual(bob_resp.status_code, 201)

        alice_stats = self.client.get("/stats", headers=alice_headers)
        self.assertEqual(alice_stats.status_code, 200)
        self.assertEqual(
            alice_stats.json(),
            {"total": 5, "applied": 2, "interview": 2, "offer": 1, "rejected": 0},
        )


if __name__ == "__main__":
    unittest.main()
