# CareerTrack — Job Application Tracker & Career Intelligence Platform

[![CareerTrack CI](https://github.com/Viraj25789/careertrack/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Viraj25789/careertrack/actions/workflows/ci.yml)

A full-stack Python web application built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **Jinja2**, **Bootstrap 5**, and **Chart.js** for managing job applications, tracking status history, preparing for interviews, analyzing profile readiness, and matching resumes against job descriptions locally and transparently.

> **GitHub Description:** Full-stack FastAPI job application tracker & career intelligence platform with JWT/cookie auth, CSRF protection, Alembic migrations, real-time Chart.js analytics, local PDF/DOCX resume matching, and CSV/PDF reporting.

---

## Key Features

- **Modern Responsive SaaS UI**
  - 11-module sidebar dashboard with Light & Dark mode, mobile drawer navigation, breadcrumbs, toast notifications, and confirmation modals.
- **Secure Authentication & Multi-User Isolation**
  - Registration & sign-in via username or email, salted `bcrypt` password hashing, JWT Bearer API auth **and** HTTP-only cookie browser sessions, signed double-submit CSRF protection, sliding-window auth rate limiting, password change, and password-confirmed account deletion.
  - Strict ownership enforcement on every private resource (applications, companies, interviews, notes, reminders, skills, learning tasks, resume match history, and per-user progress on built-in interview questions).
- **Complete Job Application Lifecycle**
  - Interactive drag-and-drop Kanban pipeline across all 8 statuses; status changes are sent to the API and validated against the server-side transition rules.
  - All 8 lifecycle statuses (`interested`, `saved`, `applied`, `assessment`, `interview`, `offer`, `rejected`, `withdrawn`) with validated status transitions and timestamped status history audit trails.
  - Search, status/location filtering, sorting (`newest`, `oldest`, `deadline`, `follow_up`, `company`), recruiter details, job descriptions, resume version tracking, and timestamped notes.
- **Real Database-Driven Analytics**
  - KPI cards, Chart.js status doughnut, monthly/weekly trends, location/category bar charts, interview conversion rate, application-to-interview ratio, follow-up alerts, and activity feed—zero fabricated statistics, with clean empty states for new accounts.
- **Profile Intelligence (Transparent & Honest)**
  - Editable career profile with an optional one-click **Load Viraj Parmar Starter Profile** action (adds zero fake applications).
  - Itemized profile completeness checklist, 9-category career readiness evaluation distinguishing *user-confirmed*, *project-evidence*, and *needs-verification* skills, 6-role suitability analysis, and prioritized recommendations.
- **Local Resume & Job Description Matcher**
  - Upload `.pdf` / `.docx` resumes (strict extension, MIME, size, and magic-byte validation) or paste text—100% local processing with no external AI API required.
  - Transparent weighted breakdown (55% skills, 15% project evidence, 15% concepts, 10% education, 5% experience) with clear non-predictive disclaimer.
- **Skills Gap & Learning Plan**
  - Compares your skills against target roles and skills parsed from your saved job descriptions, with actionable learning tasks and progress tracking.
- **Interview Preparation & Question Bank**
  - Built-in beginner-friendly question bank (Python, OOP, SQL, FastAPI, Flask, REST APIs, JWT, Database Design, Git, Data Analysis, Basic ML) plus custom questions and per-application interview prep sheets.
- **Calendar & Reminders**
  - Monthly calendar combining interviews, follow-up dates, deadlines, study tasks, and overdue reminder detection.
- **Reports & Safe Exports**
  - Scoped CSV export (with spreadsheet formula-injection neutralization) and downloadable PDF summary report generated via `reportlab`.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.12/3.13, FastAPI, Uvicorn, Pydantic v2 |
| **Database & ORM** | SQLAlchemy 2.0, Alembic migrations, PostgreSQL (production), SQLite (local dev) |
| **Frontend** | Jinja2 templates, HTML5, CSS3, Bootstrap 5, Bootstrap Icons, JavaScript, Chart.js |
| **Document Processing** | `pypdf`, `python-docx`, `reportlab` |
| **Security** | `bcrypt`, `PyJWT`, HTTP-only cookies, HMAC double-submit CSRF, rate limiting, security headers |
| **Testing** | `pytest`, `unittest`, FastAPI `TestClient` |

---

## Project Structure

```text
job-tracker/
├── main.py                      # FastAPI app, security middleware, exception handlers, /health
├── config.py                    # Environment-based configuration & DB URL normalization
├── database.py                  # SQLAlchemy engine (SQLite FK/WAL & Postgres pool_pre_ping)
├── models.py                    # Normalized 15-table SQLAlchemy 2.0 schema
├── schemas.py                   # Pydantic v2 validation & response schemas
├── auth.py                      # bcrypt hashing, JWT Bearer + HTTP-only cookie auth
├── security.py                  # CSRF, auth rate limiter, URL/file upload checks, CSV sanitizer
├── routers/
│   ├── auth.py                  # Legacy /register, /login + /api/auth/* session/account endpoints
│   ├── applications.py          # CRUD, search/filter/sort, status history, notes, /stats
│   ├── companies.py             # Tracked companies CRUD
│   ├── interviews.py            # Interview prep sheets & question bank (per-user progress)
│   ├── reminders.py             # Reminders CRUD & unified /api/calendar/events
│   ├── profile.py               # Profile intelligence, starter loader, skills & learning tasks
│   ├── matcher.py               # Local Resume vs JD analysis & history
│   ├── reports.py               # Dashboard analytics, summary, CSV/PDF exports
│   └── pages.py                 # Server-rendered Jinja2 HTML routes
├── services/
│   ├── activity_service.py      # Private user activity logging
│   ├── analytics_service.py     # Real SQL-backed dashboard metrics & trends
│   ├── export_service.py        # Safe CSV & ReportLab PDF generation
│   ├── intelligence_service.py  # Completeness, 9-area readiness, 6-role fit, skills gap
│   ├── resume_matcher_service.py# Safe PDF/DOCX extraction & weighted keyword matching
│   └── seed_service.py          # Shared skills catalog, Q-bank, optional Viraj starter profile
├── alembic/                     # Alembic configuration & versioned migrations
├── templates/                   # Bootstrap 5 Jinja2 templates + custom 404/500 pages
├── static/                      # Custom SaaS CSS & CSRF-aware JS helpers
├── tests/
│   ├── test_api.py              # Preserved v1 API regression tests (unittest)
│   └── test_careertrack.py      # Comprehensive v2 security, workflow & page tests (pytest)
├── requirements.txt
├── .env.example
├── render.yaml
├── Procfile
├── start.sh
└── Dockerfile
```

---

## Database Schema

Normalized 15-table schema managed with **Alembic** migrations (`alembic/versions/c9af1e72a857_initial_careertrack_schema.py`):
- `users`, `user_profiles`
- `companies`, `applications`, `application_status_history`, `notes`
- `interviews`, `reminders`
- `skills`, `user_skills`, `learning_tasks`
- `interview_questions`, `user_question_progress`
- `resume_match_history`, `activity_logs`

Foreign keys enforce `ON DELETE CASCADE` (or `SET NULL` for `applications.company_id`), with composite indexes on `(user_id, status)` and `(user_id, applied_date)`.

---

## Local Setup & Run

```powershell
# 1. Create and activate virtual environment (optional)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
copy .env.example .env

# 4. Run database migrations
python -m alembic upgrade head

# 5. Start the server
python -m uvicorn main:app --reload
```

Open:
- Web Application: `http://127.0.0.1:8000`
- Interactive API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

---

## Continuous Integration

GitHub Actions runs on every pull request targeting `master` and every push to `master`. The workflow installs dependencies, checks package consistency with `pip check`, compiles Python files, applies Alembic migrations to a disposable SQLite CI database, and runs both the comprehensive pytest suite and the legacy unittest regression suite. A green workflow is required evidence before considering a code change deployment-ready.

## Running Automated Tests

```powershell
# Run legacy v1 API regression tests (5 tests)
python -m unittest discover -s tests -p "test_api.py" -v

# Run comprehensive v2 test suite (8 tests)
python -m pytest tests/test_careertrack.py -v
```

### Verified Test Summary (Local)
- **Legacy v1 `unittest` suite**: `5/5 passed` (`register/login`, `JWT protection`, `CRUD & user isolation`, `filter/search`, `stats`).
- **CareerTrack v2 `pytest` suite**: `8/8 passed` (cookie + CSRF + account lifecycle, 8-status transitions & history, cross-user isolation across companies/interviews/reminders/question progress, analytics empty & populated states, Profile Intelligence & JD skills gap, Resume Matcher PDF/DOCX/spoof/extension validation, CSV formula injection protection & PDF export, health/security headers/all 11 HTML routes + custom 404).
- **Live Browser QA (`http://127.0.0.1:8000`)**: Verified registration, empty state, creating applications, Chart.js rendering, dark/light mode, Profile Intelligence starter load & tabs, Resume Matcher, and all 11 pages with **0 console errors** and **0 failed HTTP requests**.

---

## Deployment (Render + Neon PostgreSQL)

1. Push this repository to **GitHub** (verify `.env` and `*.db` are not committed). Prefer merging only after the GitHub Actions CI workflow passes.
2. Create a persistent free **PostgreSQL** database on [Neon](https://neon.tech) and copy the connection string (`postgresql://...?sslmode=require`).
3. On [Render](https://render.com), choose **New → Blueprint** (uses included `render.yaml`) or **New → Web Service**:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/health`
   - Required Env Vars: `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `DATABASE_URL=<Neon Postgres URL>`, `SECRET_KEY=<random>`, `CSRF_SECRET=<random>`, `CORS_ORIGINS=https://<your-app>.onrender.com`
4. Render runs `alembic upgrade head` before starting Uvicorn. Alembic is the single source of truth for schema changes; application startup verifies database connectivity and seeds only shared reference catalogs. It does not implicitly create or alter production tables. Open `https://<your-app>.onrender.com/health` and confirm `{"status": "ok", "database": "connected"}`.

> **Important Note on Free Hosting:** Render's free web service spins down after inactivity (~15 minutes), causing a short cold-start delay on the next request. Do **not** use SQLite on ephemeral hosting filesystems—always connect a persistent PostgreSQL database in production.

---

## Security Considerations & Honest Limitations

- Passwords are hashed with `bcrypt` (never stored or returned in plaintext).
- Browser sessions use `HttpOnly`, `SameSite=Lax`, and `Secure` (in production) cookies protected by HMAC double-submit CSRF tokens.
- File uploads validate extension (`.pdf`/`.docx`), MIME type, size limit (`5 MB`), and magic bytes before parsing—uploaded files are never executed.
- CSV exports neutralize formula-injection prefixes (`=`, `+`, `-`, `@`).
- Custom error handlers suppress stack traces, secrets, and internal paths.
- **Limitations**:
  - In-memory rate limiting resets on restart and is per-process (use Redis for multi-worker production).
  - Reminders are in-app only; email/push notifications are not configured.
  - Resume matching uses transparent local keyword/concept overlap rules and does **not** predict hiring decisions or ATS approval.

---

## Resume-Ready Project Summary

> **CareerTrack — Job Application Tracker & Career Intelligence Platform** *(Python, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL/SQLite, Jinja2, Bootstrap 5, Chart.js, pytest)*
> - Upgraded a JWT-authenticated FastAPI REST API into a multi-user SaaS web platform with a normalized 15-table schema, versioned Alembic migrations, and strict per-user data isolation.
> - Implemented secure browser auth using `bcrypt`, HTTP-only cookies, HMAC double-submit CSRF protection, auth rate limiting, safe CSV/PDF exports, and validated PDF/DOCX resume parsing.
> - Built real SQL-backed Chart.js analytics, an interview question bank with per-user progress, a transparent local Resume vs Job Description matcher, and a 9-area Profile Intelligence engine.
> - Verified functionality with 13 automated tests (`unittest` + `pytest`) and end-to-end live browser QA covering all 11 views, dark mode, and error handling.
