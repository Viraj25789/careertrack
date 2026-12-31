"""Comprehensive pytest suite for CareerTrack v2 API, security, intelligence, and pages."""

from __future__ import annotations

import io
import os
import tempfile
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ["DISABLE_RATE_LIMIT"] = "1"

from database import Base, get_db  # noqa: E402
from main import app  # noqa: E402
from services.seed_service import seed_reference_data  # noqa: E402


@pytest.fixture()
def client_and_db():
    temp_dir = tempfile.TemporaryDirectory()
    db_path = os.path.join(temp_dir.name, "test_careertrack.db")
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    seed_db = TestingSession()
    seed_reference_data(seed_db)
    seed_db.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, TestingSession
    app.dependency_overrides.clear()
    engine.dispose()
    temp_dir.cleanup()


def _create_user_token(client: TestClient, username: str, password: str = "StrongPass1") -> dict[str, str]:
    r = client.post(
        "/register",
        json={"username": username, "password": password, "email": f"{username}@example.com", "full_name": username.title()},
    )
    assert r.status_code == 201, r.text
    login = client.post("/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _web_register(client: TestClient, username: str, password: str = "StrongPass1") -> str:
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": username.title(),
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
        },
    )
    assert r.status_code == 201, r.text
    csrf = client.cookies.get("careertrack_csrf")
    assert csrf
    return csrf


# ---------------------------------------------------------------------------
# 1. Authentication, Cookie Sessions, CSRF & Account Management
# ---------------------------------------------------------------------------


def test_web_auth_cookie_csrf_and_account_lifecycle(client_and_db):
    client, _ = client_and_db
    csrf = _web_register(client, "viraj_test", "Career2026")

    # Duplicate registration fails with 409
    dup = client.post(
        "/api/auth/register",
        json={"full_name": "Dup", "username": "viraj_test", "email": "other@example.com", "password": "Career2026"},
    )
    assert dup.status_code == 409

    # Cookie mutation WITHOUT CSRF token MUST be blocked (403)
    no_csrf = client.post("/applications", json={"company": "Acme", "role": "Dev"})
    assert no_csrf.status_code == 403

    # With valid CSRF token succeeds
    ok = client.post(
        "/applications",
        json={"company": "Acme", "role": "Python Dev"},
        headers={"X-CSRF-Token": csrf},
    )
    assert ok.status_code == 201

    # Change password
    bad_pw = client.post(
        "/api/auth/change-password",
        json={"current_password": "WrongPassword1", "new_password": "NewCareer2027"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_pw.status_code == 400

    good_pw = client.post(
        "/api/auth/change-password",
        json={"current_password": "Career2026", "new_password": "NewCareer2027"},
        headers={"X-CSRF-Token": csrf},
    )
    assert good_pw.status_code == 200

    # Logout clears cookie
    client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert client.get("/api/auth/me").status_code == 401

    # Re-login with email + new password succeeds
    login_res = client.post(
        "/api/auth/login",
        json={"identifier": "viraj_test@example.com", "password": "NewCareer2027"},
    )
    assert login_res.status_code == 200
    csrf2 = client.cookies.get("careertrack_csrf")

    # Delete account requires DELETE confirmation
    bad_del = client.post(
        "/api/auth/delete-account",
        json={"password": "NewCareer2027", "confirm_text": "nope"},
        headers={"X-CSRF-Token": csrf2},
    )
    assert bad_del.status_code == 400

    good_del = client.post(
        "/api/auth/delete-account",
        json={"password": "NewCareer2027", "confirm_text": "DELETE"},
        headers={"X-CSRF-Token": csrf2},
    )
    assert good_del.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


# ---------------------------------------------------------------------------
# 2. Applications Lifecycle, Status History, Search/Filter/Sort & Isolation
# ---------------------------------------------------------------------------


def test_applications_statuses_history_filters_and_isolation(client_and_db):
    client, _ = client_and_db
    h_alice = _create_user_token(client, "alice")
    h_bob = _create_user_token(client, "bob")

    # Create with rich fields + JD
    res = client.post(
        "/applications",
        headers=h_alice,
        json={
            "company": "TatvaSoft",
            "role": "Junior Python Backend Developer",
            "status": "applied",
            "location": "Ahmedabad, Gujarat",
            "work_mode": "On-site",
            "category": "Backend Developer",
            "salary_range": "3.5 - 5 LPA",
            "job_link": "https://careers.tatvasoft.example/python",
            "job_description": "Looking for Python, FastAPI, PostgreSQL, SQL, Docker, and pytest experience.",
            "next_follow_up_date": (date.today() - timedelta(days=2)).isoformat(),
        },
    )
    assert res.status_code == 201
    app_id = res.json()["id"]

    # Reject dangerous URL scheme
    bad_url = client.post(
        "/applications",
        headers=h_alice,
        json={"company": "Evil", "role": "Dev", "job_link": "javascript:alert(1)"},
    )
    assert bad_url.status_code == 422

    # Valid status transition applied -> assessment -> interview
    r1 = client.put(
        f"/applications/{app_id}",
        headers=h_alice,
        json={"status": "assessment", "status_change_note": "Sent coding link"},
    )
    assert r1.status_code == 200
    r2 = client.put(
        f"/applications/{app_id}",
        headers=h_alice,
        json={"status": "offer", "status_change_note": "Final offer"},
    )
    assert r2.status_code == 200

    # Invalid status transition offer -> interested MUST fail (422)
    invalid_t = client.put(
        f"/applications/{app_id}",
        headers=h_alice,
        json={"status": "interested"},
    )
    assert invalid_t.status_code == 422

    # History recorded all 3 steps
    hist = client.get(f"/applications/{app_id}/history", headers=h_alice)
    assert hist.status_code == 200
    assert len(hist.json()) == 3
    assert hist.json()[0]["new_status"] == "offer"

    # Cross-user isolation on applications & history
    assert client.get(f"/applications/{app_id}", headers=h_bob).status_code == 404
    assert client.get(f"/applications/{app_id}/history", headers=h_bob).status_code == 404
    assert client.put(f"/applications/{app_id}", headers=h_bob, json={"notes": "hacked"}).status_code == 404
    assert client.delete(f"/applications/{app_id}", headers=h_bob).status_code == 404

    # Search, location filter & sort
    search = client.get("/api/applications?q=tatva&location=ahmedabad&sort=company", headers=h_alice)
    assert search.status_code == 200
    assert len(search.json()) == 1


def test_cross_user_isolation_on_companies_interviews_reminders_questions(client_and_db):
    client, _ = client_and_db
    h_alice = _create_user_token(client, "alice_iso")
    h_bob = _create_user_token(client, "bob_iso")

    # Alice creates company, app, interview, reminder
    comp = client.post("/api/companies", headers=h_alice, json={"name": "PrivateCorp"})
    assert comp.status_code == 201
    comp_id = comp.json()["id"]

    app_r = client.post("/applications", headers=h_alice, json={"company": "PrivateCorp", "role": "Dev"})
    app_id = app_r.json()["id"]

    iv = client.post(
        "/api/interviews",
        headers=h_alice,
        json={"application_id": app_id, "round_name": "HR Screen"},
    )
    assert iv.status_code == 201
    iv_id = iv.json()["id"]

    rem = client.post(
        "/api/reminders",
        headers=h_alice,
        json={"title": "Secret follow up", "due_at": datetime.now(timezone.utc).isoformat()},
    )
    assert rem.status_code == 201
    rem_id = rem.json()["id"]

    # Built-in question progress must be isolated per user
    qs_a = client.get("/api/interview-questions", headers=h_alice).json()
    assert len(qs_a) >= 20
    q_id = qs_a[0]["id"]
    client.put(f"/api/interview-questions/{q_id}", headers=h_alice, json={"is_practiced": True, "user_notes": "Alice note"})

    qs_b = client.get("/api/interview-questions", headers=h_bob).json()
    q_b = next(x for x in qs_b if x["id"] == q_id)
    assert q_b["is_practiced"] is False
    assert q_b["user_notes"] == ""

    # Bob cannot access or delete Alice's records
    assert client.put(f"/api/companies/{comp_id}", headers=h_bob, json={"name": "Stolen"}).status_code == 404
    assert client.delete(f"/api/companies/{comp_id}", headers=h_bob).status_code == 404
    assert client.delete(f"/api/interviews/{iv_id}", headers=h_bob).status_code == 404
    assert client.delete(f"/api/reminders/{rem_id}", headers=h_bob).status_code == 404
    assert client.post("/api/interviews", headers=h_bob, json={"application_id": app_id}).status_code == 404


# ---------------------------------------------------------------------------
# 3. Analytics, Profile Intelligence & Skills Gap
# ---------------------------------------------------------------------------


def test_dashboard_analytics_empty_and_populated(client_and_db):
    client, _ = client_and_db
    h = _create_user_token(client, "analytics_u")

    empty = client.get("/api/analytics/dashboard", headers=h).json()
    assert empty["has_data"] is False
    assert empty["summary"]["total"] == 0

    client.post("/applications", headers=h, json={"company": "A", "role": "Py Dev", "status": "applied", "location": "Ahmedabad", "category": "Backend Developer"})
    client.post("/applications", headers=h, json={"company": "B", "role": "Data", "status": "interview", "location": "Pune", "category": "Data Analyst"})
    client.post("/applications", headers=h, json={"company": "C", "role": "Py Dev", "status": "saved", "location": "Remote"})

    pop = client.get("/api/analytics/dashboard", headers=h).json()
    assert pop["has_data"] is True
    assert pop["summary"]["total"] == 3
    assert pop["summary"]["interview_conversion_rate"] == 50.0  # 1 interview of 2 submitted (excl. saved)


def test_profile_intelligence_and_skills_gap(client_and_db):
    client, _ = client_and_db
    h = _create_user_token(client, "viraj_pi")

    # Load Viraj starter profile (must NOT overwrite existing name or create fake applications!)
    res = client.post("/api/profile/load-starter", headers=h)
    assert res.status_code == 200
    data = res.json()
    assert data["profile"]["location"] == "Bhavnagar, Gujarat, India"
    assert len(data["profile"]["projects"]) == 5
    assert len(data["career_readiness"]) == 9
    assert len(data["role_suitability"]) == 6
    assert data["completeness"]["percentage"] > 30
    assert len(data["recommendations"]) > 0
    assert client.get("/stats", headers=h).json()["total"] == 0

    # Save a JD mentioning Docker and pytest and confirm Skills Gap catches it
    client.post(
        "/applications",
        headers=h,
        json={
            "company": "CloudCo",
            "role": "FastAPI Developer",
            "job_description": "We need Python, FastAPI, Docker, pytest, and PostgreSQL experience.",
        },
    )
    gap = client.get("/api/skills-gap?target_role=FastAPI+Developer", headers=h).json()
    assert gap["saved_jds_analyzed"] == 1
    gap_names = {g["skill_name"] for g in gap["gaps"]}
    assert "Docker" in gap_names
    assert "pytest" in gap_names


# ---------------------------------------------------------------------------
# 4. Resume Matcher (validation, security, PDF/DOCX extraction, transparent scoring)
# ---------------------------------------------------------------------------


def test_resume_matcher_validation_and_scoring(client_and_db):
    client, _ = client_and_db
    h = _create_user_token(client, "matcher_u")

    # Too short / empty JD rejected
    bad_jd = client.post(
        "/api/matcher/analyze",
        headers=h,
        data={"resume_text": "Python FastAPI SQL developer with B.E. Computer Engineering.", "job_description": "short"},
    )
    assert bad_jd.status_code == 400

    # Unsupported extension rejected
    bad_ext = client.post(
        "/api/matcher/analyze",
        headers=h,
        data={"job_description": "We are hiring a Junior Python Backend Developer with FastAPI and SQL experience."},
        files={"resume_file": ("virus.exe", b"MZ\x90\x00evil", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Spoofed PDF (wrong magic bytes) rejected
    fake_pdf = client.post(
        "/api/matcher/analyze",
        headers=h,
        data={"job_description": "We are hiring a Junior Python Backend Developer with FastAPI and SQL experience."},
        files={"resume_file": ("resume.pdf", b"NOT_A_REAL_PDF_CONTENT", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Valid text analysis
    ok = client.post(
        "/api/matcher/analyze",
        headers=h,
        data={
            "target_role": "FastAPI Developer",
            "resume_text": (
                "Viraj Parmar — B.E. Computer Engineering. Python Developer Intern. "
                "Projects: Job Application Tracker API using FastAPI, SQL, SQLite, JWT, Pydantic, Git and GitHub. "
                "Experience with authentication and REST APIs."
            ),
            "job_description": (
                "Fresher / Entry-level FastAPI Developer. Requirements: B.E. Computer Engineering, "
                "Python, FastAPI, Pydantic, SQL, PostgreSQL, Docker, pytest, REST APIs, authentication."
            ),
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert 0 <= body["overall_score"] <= 100
    assert "Python" in body["matching_skills"]
    assert "FastAPI" in body["matching_skills"]
    assert "Docker" in body["missing_skills"]
    assert len(body["scoring_breakdown"]) == 5
    assert "does not predict" in body["disclaimer"].lower()

    # Valid DOCX upload parsing
    from docx import Document

    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Viraj Parmar — B.E. Computer Engineering. Projects: FastAPI, Python, SQL, JWT, GitHub.")
    doc.save(buf)
    docx_res = client.post(
        "/api/matcher/analyze",
        headers=h,
        data={"job_description": "Seeking entry-level Python FastAPI developer with SQL and REST APIs."},
        files={
            "resume_file": (
                "viraj_resume.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_res.status_code == 200
    assert "FastAPI" in docx_res.json()["matching_skills"]


# ---------------------------------------------------------------------------
# 5. CSV / PDF Exports, Health, Security Headers & All HTML Pages
# ---------------------------------------------------------------------------


def test_exports_csv_formula_protection_and_pdf(client_and_db):
    client, _ = client_and_db
    h_alice = _create_user_token(client, "exp_alice")
    h_bob = _create_user_token(client, "exp_bob")

    client.post(
        "/applications",
        headers=h_alice,
        json={"company": "=CMD|' /C calc'!A0", "role": "Dev", "notes": "Alice secret"},
    )
    client.post("/applications", headers=h_bob, json={"company": "BobOnlyCo", "role": "QA"})

    csv_resp = client.get("/api/reports/export/csv", headers=h_alice)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "'=CMD|" in csv_resp.text  # Formula injection neutralized
    assert "BobOnlyCo" not in csv_resp.text  # Isolated

    pdf_resp = client.get("/api/reports/export/pdf", headers=h_alice)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")


def test_health_headers_and_all_pages_render(client_and_db):
    client, _ = client_and_db
    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers.get("X-Content-Type-Options") == "nosniff"
    assert health.headers.get("X-Frame-Options") == "DENY"

    # Unauthenticated access to private pages redirects to /login
    for path in ["/dashboard", "/applications", "/applications/new", "/calendar", "/companies", "/interviews", "/profile", "/matcher", "/skills", "/reports", "/settings"]:
        r = client.get(path, headers={"Accept": "text/html"}, follow_redirects=False)
        assert r.status_code in {303, 307}, f"{path} returned {r.status_code}"

    # Authenticated access to all 11 navigation pages returns 200
    csrf = _web_register(client, "page_walker", "CareerPass9")
    created = client.post(
        "/applications",
        json={"company": "PageCo", "role": "Python Dev"},
        headers={"X-CSRF-Token": csrf},
    )
    app_id = created.json()["id"]

    for path in [
        "/", "/dashboard", "/applications", "/applications/new",
        f"/applications/{app_id}", f"/applications/{app_id}/edit",
        "/calendar", "/companies", "/interviews", "/profile",
        "/matcher", "/skills", "/reports", "/settings",
    ]:
        r = client.get(path, headers={"Accept": "text/html"})
        assert r.status_code == 200, f"{path} failed with {r.status_code}"
        assert "CareerTrack" in r.text
        if path == "/applications":
            assert 'id="appsBoardWrap"' in r.text
            assert 'id="boardViewBtn"' in r.text

    # Custom 404 HTML page
    not_found = client.get("/does-not-exist", headers={"Accept": "text/html"})
    assert not_found.status_code == 404
    assert "Page not found" in not_found.text
