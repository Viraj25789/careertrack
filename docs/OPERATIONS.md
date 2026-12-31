# CareerTrack Operations Guide

This guide documents the deployment workflow for the existing Render + Neon setup. It does not require replacing the current Neon project or resetting production data.

## Production architecture

- GitHub repository: `Viraj25789/careertrack`
- Application branch used by Render: `master`
- Web service: Render
- Production database: Neon PostgreSQL
- Application server: Uvicorn running the FastAPI ASGI app
- Health endpoint: `/health`

## Safe deployment sequence

1. Create a feature branch from `master`.
2. Make a small, reviewable change.
3. Run the local test commands below.
4. Open a pull request into `master`.
5. Wait for the `CareerTrack CI` GitHub Actions workflow to pass.
6. Review the changes and merge the pull request.
7. Render deploys the updated `master` branch.
8. Wait for the Render deploy to finish.
9. Open `/health` and verify both application and database status.
10. Sign in and test a read/write workflow using a non-sensitive test record.

Do not run production schema changes manually from a local machine unless the migration has been reviewed and a database recovery plan is available.

## Database migration policy

Alembic is the only schema-management mechanism.

- Create a migration when a model/schema change is needed.
- Review generated migration code before deployment.
- Apply migrations using `python -m alembic upgrade head`.
- Render's start command applies migrations before Uvicorn starts.
- Application startup checks database connectivity and seeds shared reference catalogs only.
- Do not use `Base.metadata.create_all()` as a production migration mechanism.
- Never drop, recreate, or reset the Neon production database to fix a migration.

For local development:

```bash
python -m alembic upgrade head
python -m uvicorn main:app --reload
```

## Neon connection guidance

- Keep the connection string only in Render's `DATABASE_URL` environment variable and local untracked `.env`.
- Never paste database URLs, passwords, or API tokens into GitHub issues, commits, screenshots, or logs.
- Use Neon's pooled connection endpoint for normal web application traffic when appropriate for the configured SQLAlchemy driver and workload.
- Use a direct connection endpoint for schema migrations if the pooler does not support the migration operation.
- Keep SSL enabled.
- Do not rotate credentials unless the new connection string can be safely installed in Render and verified.

The current application normalizes PostgreSQL URLs to the `psycopg2` SQLAlchemy driver, so keep the `psycopg2-binary` package installed unless the application is deliberately migrated and tested with another driver.

## Render environment checklist

The service should have the following environment variables configured:

- `DATABASE_URL`
- `SECRET_KEY`
- `CSRF_SECRET`
- `ENVIRONMENT=production`
- `COOKIE_SECURE=true`
- `CORS_ORIGINS=https://<actual-render-hostname>`

Never expose the values of secret variables. Check variable names and presence only.

## Health and smoke checks

- `GET /health` should return HTTP 200 and `database: connected`.
- `GET /docs` should load the API documentation.
- Register/login should work.
- A signed-in user should be able to create, view, update, and delete their own test application.
- A second user must not be able to access the first user's records.
- A created record should remain present after a normal application redeploy.

Render's free web services can spin down after inactivity. A slow first response after idle time is a hosting-plan limitation and does not by itself indicate an application failure.

## CI workflow

The GitHub Actions workflow at `.github/workflows/ci.yml` runs:

1. Dependency installation and `pip check`.
2. Python bytecode compilation.
3. Alembic migrations against a disposable CI SQLite database.
4. The v2 pytest suite.
5. The legacy unittest regression suite.

CI uses temporary, non-production credentials and a disposable database. It must never connect to the production Neon database.
