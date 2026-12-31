# Job Application Tracker API

A FastAPI REST API for tracking personal job applications with JWT authentication, per-user data isolation, status filtering, company search, and application statistics.

## Features

- **JWT Authentication**: Register accounts and log in to receive signed Bearer tokens (`bcrypt` password hashing + `PyJWT`).
- **Per-User Data Isolation**: Every application is scoped to the authenticated user; accessing or modifying another user's record returns `404`.
- **Full Application Lifecycle**: Create, read, update (`applied` -> `interview` -> `offer` / `rejected`), and delete job applications.
- **Filtering & Search**: Filter by `?status=interview`, search by partial case-insensitive `?company=tech`, or combine both.
- **Application Stats**: `GET /stats` aggregates counts per status using SQL `GROUP BY status`.

## Tech Stack

- **Framework**: FastAPI + Uvicorn
- **Database / ORM**: SQLite + SQLAlchemy 2.0
- **Validation**: Pydantic v2
- **Auth**: PyJWT + bcrypt
- **Testing**: `unittest` + FastAPI `TestClient`

## Project Structure

```text
job-tracker/
├── main.py                  # FastAPI app entry point & startup table creation
├── database.py              # SQLAlchemy engine, session factory, Base, get_db
├── models.py                # User and Application ORM models + ApplicationStatus enum
├── schemas.py               # Pydantic request/response schemas & validation
├── auth.py                  # Password hashing, JWT creation, get_current_user dependency
├── routers/
│   ├── __init__.py
│   ├── auth.py              # POST /register, POST /login
│   └── applications.py      # CRUD /applications, filtering/search, GET /stats
├── tests/
│   └── test_api.py          # End-to-end API test suite
├── requirements.txt
├── .env.example
└── .gitignore
```

## Data Model

- **`users`**: `id`, `username` (unique), `password` (bcrypt hash)
- **`applications`**: `id`, `user_id` (FK -> `users.id`), `company`, `role`, `status` (`applied` | `interview` | `offer` | `rejected`), `applied_date`, `job_link`, `notes`

## Getting Started

1. **Install dependencies** (recommended inside a virtual environment):
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   # source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Configure environment variables** (optional for local development):
   ```bash
   copy .env.example .env
   ```
   Update `SECRET_KEY` in `.env` before deploying anywhere beyond local development.

3. **Run the API server**:
   ```bash
   uvicorn main:app --reload
   ```
   Open interactive Swagger docs at `http://127.0.0.1:8000/docs`.

4. **Run the test suite**:
   ```bash
   python -m unittest discover -s tests -v
   ```

## API Endpoints

### Authentication

#### `POST /register`
Create a new user account (`201 Created`).

Request:
```json
{
  "username": "alex_dev",
  "password": "strongpassword"
}
```

Response (`201`):
```json
{
  "id": 1,
  "username": "alex_dev"
}
```

#### `POST /login`
Authenticate and receive a JWT access token (`200 OK`).

Request:
```json
{
  "username": "alex_dev",
  "password": "strongpassword"
}
```

Response (`200`):
```json
{
  "access_token": "<jwt-token>",
  "token_type": "bearer"
}
```

For all protected endpoints below, include the header:
```text
Authorization: Bearer <jwt-token>
```

---

### Applications (Protected)

#### `POST /applications`
Create a new job application (`201 Created`). `status` defaults to `"applied"` and `applied_date` defaults to today's date if omitted.

Request:
```json
{
  "company": "TechCorp",
  "role": "Python Backend Engineer",
  "status": "applied",
  "applied_date": "2026-12-09",
  "job_link": "https://careers.techcorp.com/jobs/42",
  "notes": "Applied directly on company careers page"
}
```

#### `GET /applications`
List your applications. Supports optional query parameters:
- `?status=interview` (`applied`, `interview`, `offer`, `rejected`)
- `?company=tech` (case-insensitive partial match)
- `?status=interview&company=tech` (both combined)

#### `GET /applications/{id}`
Retrieve a single application you own (`200 OK`), or `404 Not Found`.

#### `PUT /applications/{id}`
Update any field(s) on an application you own (`200 OK`), or `404 Not Found`.

Request (partial update example):
```json
{
  "status": "interview",
  "notes": "Technical screen scheduled for Thursday"
}
```

#### `DELETE /applications/{id}`
Delete an application you own (`204 No Content`), or `404 Not Found`.

---

### Statistics (Protected)

#### `GET /stats`
Return counts of your applications grouped by status (`200 OK`).

Response:
```json
{
  "total": 5,
  "applied": 2,
  "interview": 2,
  "offer": 1,
  "rejected": 0
}
```
