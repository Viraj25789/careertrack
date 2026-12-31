"""Server-rendered Jinja2 HTML pages for CareerTrack SaaS UI."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user_optional
from config import settings
from database import get_db
from models import (
    ALLOWED_STATUS_TRANSITIONS,
    Application,
    ApplicationStatus,
    ApplicationStatusHistory,
    Interview,
    Note,
    User,
)
from security import generate_csrf_token, set_csrf_cookie, verify_csrf_token
from services.intelligence_service import ROLE_BLUEPRINTS

templates = Jinja2Templates(directory="templates")
router = APIRouter(include_in_schema=False)


def _csrf_for_request(request: Request) -> str:
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if existing and verify_csrf_token(existing):
        return existing
    return generate_csrf_token()


def _render(
    request: Request,
    template_name: str,
    context: dict,
    user: Optional[User] = None,
    status_code: int = 200,
) -> HTMLResponse:
    csrf_token = _csrf_for_request(request)
    full_context = {
        "request": request,
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "user": user,
        "csrf_token": csrf_token,
        "all_statuses": [s.value for s in ApplicationStatus],
        "role_options": [b["role"] for b in ROLE_BLUEPRINTS],
        **context,
    }
    response = templates.TemplateResponse(
        request=request,
        name=template_name,
        context=full_context,
        status_code=status_code,
    )
    if request.cookies.get(settings.CSRF_COOKIE_NAME) != csrf_token:
        set_csrf_cookie(response, csrf_token)
    return response


def _redirect_login() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/", response_class=HTMLResponse)
def page_home(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _render(
            request,
            "auth/login.html",
            {"page_title": "Sign In — CareerTrack", "mode": "login"},
        )
    return _render(
        request,
        "dashboard.html",
        {"page_title": "Dashboard", "active_nav": "dashboard", "breadcrumbs": ["Dashboard"]},
        user=user,
    )


@router.get("/dashboard", response_class=HTMLResponse)
def page_dashboard(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "dashboard.html",
        {"page_title": "Dashboard", "active_nav": "dashboard", "breadcrumbs": ["Dashboard"]},
        user=user,
    )


@router.get("/login", response_class=HTMLResponse)
def page_login(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is not None:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    return _render(
        request,
        "auth/login.html",
        {"page_title": "Sign In", "mode": "login"},
    )


@router.get("/register", response_class=HTMLResponse)
def page_register(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is not None:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    return _render(
        request,
        "auth/register.html",
        {"page_title": "Create Account", "mode": "register"},
    )


@router.get("/applications/{application_id}/edit", response_class=HTMLResponse)
def page_edit_application(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    record = (
        db.query(Application)
        .filter(Application.id == application_id, Application.user_id == user.id)
        .first()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    return _render(
        request,
        "application_form.html",
        {
            "page_title": f"Edit {record.company}",
            "active_nav": "applications",
            "breadcrumbs": ["Dashboard", "My Applications", record.company, "Edit"],
            "app_record": record,
        },
        user=user,
    )


@router.get("/calendar", response_class=HTMLResponse)
def page_calendar(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "calendar.html",
        {
            "page_title": "Calendar & Reminders",
            "active_nav": "calendar",
            "breadcrumbs": ["Dashboard", "Calendar"],
        },
        user=user,
    )


@router.get("/companies", response_class=HTMLResponse)
def page_companies(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "companies.html",
        {
            "page_title": "Companies",
            "active_nav": "companies",
            "breadcrumbs": ["Dashboard", "Companies"],
        },
        user=user,
    )


@router.get("/interviews", response_class=HTMLResponse)
def page_interviews(
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    user_apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(func.lower(Application.company).asc())
        .all()
    )
    return _render(
        request,
        "interviews.html",
        {
            "page_title": "Interview Preparation",
            "active_nav": "interviews",
            "breadcrumbs": ["Dashboard", "Interview Preparation"],
            "user_apps": user_apps,
        },
        user=user,
    )


@router.get("/profile", response_class=HTMLResponse)
def page_profile(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "profile.html",
        {
            "page_title": "Profile Intelligence",
            "active_nav": "profile",
            "breadcrumbs": ["Dashboard", "Profile Intelligence"],
        },
        user=user,
    )


@router.get("/matcher", response_class=HTMLResponse)
def page_matcher(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "matcher.html",
        {
            "page_title": "Resume & Job Matcher",
            "active_nav": "matcher",
            "breadcrumbs": ["Dashboard", "Resume & Job Matcher"],
        },
        user=user,
    )


@router.get("/skills", response_class=HTMLResponse)
def page_skills(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "skills.html",
        {
            "page_title": "Skills & Learning Plan",
            "active_nav": "skills",
            "breadcrumbs": ["Dashboard", "Skills & Learning Plan"],
        },
        user=user,
    )


@router.get("/reports", response_class=HTMLResponse)
def page_reports(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "reports.html",
        {
            "page_title": "Reports & Exports",
            "active_nav": "reports",
            "breadcrumbs": ["Dashboard", "Reports"],
        },
        user=user,
    )


@router.get("/settings", response_class=HTMLResponse)
def page_settings(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user is None:
        return _redirect_login()
    return _render(
        request,
        "settings.html",
        {
            "page_title": "Settings",
            "active_nav": "settings",
            "breadcrumbs": ["Dashboard", "Settings"],
        },
        user=user,
    )
