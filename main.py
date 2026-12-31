"""CareerTrack — Job Application Tracker & Career Intelligence Platform."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import settings
from database import SessionLocal, check_db_connection
from routers import applications, auth, companies, interviews, matcher, pages, profile, reminders, reports, resume_library
from security import configure_logging
from services.seed_service import seed_reference_data

configure_logging()
logger = logging.getLogger("careertrack.app")
error_templates = Jinja2Templates(directory="templates")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Verify the configured database and seed shared reference catalogs.

    Database schema changes are managed exclusively by Alembic. In particular,
    production startup must never create tables implicitly or silently continue
    after a failed migration/database connection.
    """
    if not check_db_connection():
        raise RuntimeError(
            "CareerTrack could not connect to its configured database. "
            "Check DATABASE_URL and database availability."
        )

    # Seed only shared reference data. This operation is idempotent and does
    # not create, overwrite, or delete a user's applications or profile.
    with SessionLocal() as db:
        seed_reference_data(db)

    logger.info(
        "%s v%s started (%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    yield


app = FastAPI(
    title="CareerTrack — Job Application Tracker & Career Intelligence API",
    description="Track job applications, career intelligence, resume matching, interview preparation, and analytics.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Restrictive CORS using configured origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


# Security response headers
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.IS_PRODUCTION:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


def _wants_html(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    path = request.url.path
    if path.startswith("/api/") or path in {"/register", "/login", "/applications", "/stats"} and "application/json" in accept:
        return False
    return "text/html" in accept and not path.startswith("/api/")


# ---------------------------------------------------------------------------
# Centralized Exception Handlers (never expose stack traces or secrets)
# ---------------------------------------------------------------------------


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and _wants_html(request):
        return error_templates.TemplateResponse(
            request=request,
            name="errors/404.html",
            context={"request": request, "app_name": settings.APP_NAME, "detail": exc.detail},
            status_code=404,
        )
    if exc.status_code >= 500 and _wants_html(request):
        return error_templates.TemplateResponse(
            request=request,
            name="errors/500.html",
            context={"request": request, "app_name": settings.APP_NAME},
            status_code=exc.status_code,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    # Return clean field-level messages without leaking internals
    errors = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        msg = err.get("msg", "Invalid value")
        if msg.startswith("Value error, "):
            msg = msg.replace("Value error, ", "", 1)
        errors.append({"loc": err.get("loc", []), "msg": msg, "type": err.get("type", "value_error"), "field": loc})
    summary = errors[0]["msg"] if errors else "Request validation failed."
    return JSONResponse(
        status_code=422,
        content={"detail": errors if len(errors) > 1 else summary, "errors": errors},
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, _exc: SQLAlchemyError):
    logger.error("Database error handling %s %s", request.method, request.url.path)
    if _wants_html(request):
        return error_templates.TemplateResponse(
            request=request,
            name="errors/500.html",
            context={"request": request, "app_name": settings.APP_NAME},
            status_code=500,
        )
    return JSONResponse(
        status_code=503,
        content={"detail": "A temporary database error occurred. Please try again shortly."},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, _exc: Exception):
    logger.exception("Unhandled server error on %s %s", request.method, request.url.path)
    if _wants_html(request):
        return error_templates.TemplateResponse(
            request=request,
            name="errors/500.html",
            context={"request": request, "app_name": settings.APP_NAME},
            status_code=500,
        )
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our side. Please try again."},
    )


# Mount static assets
app.mount("/static", StaticFiles(directory="static"), name="static")


# Health check endpoint (for Render/Railway/monitoring)
@app.get("/health", tags=["Health"], summary="Service and database health check")
def health_check() -> JSONResponse:
    db_ok = check_db_connection()
    payload = {
        "status": "ok" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": "connected" if db_ok else "unreachable",
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=payload)


# Register API routers first, then HTML pages
app.include_router(auth.router)
app.include_router(applications.router)
app.include_router(companies.router)
app.include_router(interviews.router)
app.include_router(reminders.router)
app.include_router(profile.router)
app.include_router(matcher.router)
app.include_router(resume_library.router)
app.include_router(reports.router)
app.include_router(pages.router)
