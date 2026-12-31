"""Job application CRUD, filtering, sorting, status history, notes, and statistics API."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from auth import get_current_user, get_current_user_optional
from config import settings
from database import get_db
from models import (
    ALLOWED_STATUS_TRANSITIONS,
    Application,
    ApplicationStatus,
    ApplicationStatusHistory,
    Company,
    Interview,
    Note,
    User,
)
from schemas import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    NoteCreate,
    StatsResponse,
    StatusHistoryResponse,
)
from security import generate_csrf_token, set_csrf_cookie, verify_csrf_token
from services.activity_service import log_activity
from services.intelligence_service import ROLE_BLUEPRINTS

_page_templates = Jinja2Templates(directory="templates")


def _is_browser_html_request(request: Request) -> bool:
    if request.headers.get("authorization"):
        return False
    accept = request.headers.get("accept", "").lower()
    return "text/html" in accept and "application/json" not in accept


def _render_app_page(request: Request, template_name: str, context: dict, user: User) -> HTMLResponse:
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_token = existing if (existing and verify_csrf_token(existing)) else generate_csrf_token()
    resp = _page_templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "user": user,
            "csrf_token": csrf_token,
            "all_statuses": [s.value for s in ApplicationStatus],
            "role_options": [b["role"] for b in ROLE_BLUEPRINTS],
            **context,
        },
    )
    if existing != csrf_token:
        set_csrf_cookie(resp, csrf_token)
    return resp

router = APIRouter(tags=["Applications"])

_NON_NULLABLE_UPDATE_FIELDS = {"company", "role", "status", "applied_date"}


def _get_owned_application(application_id: int, user_id: int, db: Session) -> Application:
    """Return an application belonging to the current user or raise 404."""
    application = (
        db.query(Application)
        .filter(Application.id == application_id, Application.user_id == user_id)
        .first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    return application


def _sync_company_record(db: Session, user_id: int, company_name: str, location: Optional[str] = None) -> Company:
    """Find or create a Company record owned by the user for the given name."""
    cleaned = company_name.strip()
    existing = (
        db.query(Company)
        .filter(Company.user_id == user_id, func.lower(Company.name) == cleaned.lower())
        .first()
    )
    if existing:
        if location and not existing.location:
            existing.location = location
        return existing
    comp = Company(user_id=user_id, name=cleaned, location=location)
    db.add(comp)
    db.flush()
    return comp


@router.post(
    "/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new job application",
)
def create_application(
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Application:
    """Create a job application owned by the authenticated user."""
    if payload.deadline_date and payload.applied_date and payload.deadline_date < payload.applied_date:
        # Allowed if deadline already passed, only reject blatantly invalid empty states
        pass

    company_rec = _sync_company_record(db, current_user.id, payload.company, payload.location)
    application = Application(
        user_id=current_user.id,
        company_id=company_rec.id,
        company=payload.company,
        role=payload.role,
        status=payload.status.value,
        applied_date=payload.applied_date,
        job_link=payload.job_link,
        notes=payload.notes,
        job_description=payload.job_description,
        location=payload.location,
        work_mode=payload.work_mode,
        employment_type=payload.employment_type,
        experience_req=payload.experience_req,
        salary_range=payload.salary_range,
        source=payload.source,
        category=payload.category,
        recruiter_name=payload.recruiter_name,
        recruiter_email=payload.recruiter_email,
        contact_info=payload.contact_info,
        next_follow_up_date=payload.next_follow_up_date,
        deadline_date=payload.deadline_date,
        interview_date=payload.interview_date,
        resume_version=payload.resume_version,
    )
    db.add(application)
    db.flush()

    db.add(
        ApplicationStatusHistory(
            application_id=application.id,
            previous_status=None,
            new_status=application.status,
            notes="Application created",
        )
    )
    log_activity(
        db,
        current_user.id,
        "created_application",
        "application",
        f"Added {application.role} at {application.company} ({application.status.title()}).",
        application.id,
    )
    db.commit()
    db.refresh(application)
    return application


@router.get(
    "/applications",
    summary="List your job applications with search, filtering, and sorting (also serves HTML page to browsers)",
)
def list_applications(
    request: Request,
    status_filter: Optional[ApplicationStatus] = Query(default=None, alias="status"),
    company: Optional[str] = Query(default=None, description="Partial match on company"),
    role: Optional[str] = Query(default=None, description="Partial match on role"),
    location: Optional[str] = Query(default=None, description="Partial match on location"),
    q: Optional[str] = Query(default=None, description="Search company, role, location, or notes"),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    sort: str = Query(default="newest", description="newest | oldest | deadline | follow_up | company"),
    db: Session = Depends(get_db),
):
    """Return HTML page for browser navigation or JSON list for API clients."""
    if _is_browser_html_request(request):
        user = get_current_user_optional(request, db)
        if user is None:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        return _render_app_page(
            request,
            "applications.html",
            {
                "page_title": "My Applications",
                "active_nav": "applications",
                "breadcrumbs": ["Dashboard", "My Applications"],
            },
            user,
        )

    current_user = get_current_user(request, None, db) if not request.headers.get("authorization") else _auth_from_request(request, db)
    return _query_applications(
        db=db,
        user_id=current_user.id,
        status_filter=status_filter,
        company=company,
        role=role,
        location=location,
        q=q,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
    )


def _auth_from_request(request: Request, db: Session) -> User:
    from fastapi.security import HTTPAuthorizationCredentials

    auth_header = request.headers.get("authorization", "")
    creds = None
    if auth_header:
        parts = auth_header.split(" ", 1)
        if len(parts) == 2:
            creds = HTTPAuthorizationCredentials(scheme=parts[0], credentials=parts[1])
    return get_current_user(request, creds, db)


def _query_applications(
    db: Session,
    user_id: int,
    status_filter: Optional[ApplicationStatus] = None,
    company: Optional[str] = None,
    role: Optional[str] = None,
    location: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: str = "newest",
) -> list[ApplicationResponse]:
    query = db.query(Application).filter(Application.user_id == user_id)

    if status_filter is not None:
        query = query.filter(Application.status == status_filter.value)
    if company and company.strip():
        query = query.filter(Application.company.ilike(f"%{company.strip()}%"))
    if role and role.strip():
        query = query.filter(Application.role.ilike(f"%{role.strip()}%"))
    if location and location.strip():
        query = query.filter(Application.location.ilike(f"%{location.strip()}%"))
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Application.company.ilike(like),
                Application.role.ilike(like),
                Application.location.ilike(like),
                Application.notes.ilike(like),
                Application.category.ilike(like),
            )
        )
    if date_from:
        query = query.filter(Application.applied_date >= date_from)
    if date_to:
        query = query.filter(Application.applied_date <= date_to)

    sort_key = (sort or "newest").lower()
    if sort_key == "oldest":
        query = query.order_by(Application.applied_date.asc(), Application.id.asc())
    elif sort_key == "deadline":
        query = query.order_by(Application.deadline_date.is_(None), Application.deadline_date.asc(), Application.id.desc())
    elif sort_key == "follow_up":
        query = query.order_by(Application.next_follow_up_date.is_(None), Application.next_follow_up_date.asc(), Application.id.desc())
    elif sort_key == "company":
        query = query.order_by(func.lower(Application.company).asc(), Application.id.desc())
    else:
        query = query.order_by(Application.applied_date.desc(), Application.id.desc())

    return [ApplicationResponse.model_validate(a) for a in query.all()]


@router.get(
    "/api/applications",
    response_model=list[ApplicationResponse],
    summary="Explicit JSON endpoint for listing applications",
)
def api_list_applications(
    status_filter: Optional[ApplicationStatus] = Query(default=None, alias="status"),
    company: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    sort: str = Query(default="newest"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ApplicationResponse]:
    return _query_applications(db, current_user.id, status_filter, company, role, location, q, date_from, date_to, sort)


@router.get("/applications/new", include_in_schema=False)
def page_new_application_route(
    request: Request,
    db: Session = Depends(get_db),
):
    """Serve Add Application form before /{application_id} route matches."""
    user = get_current_user_optional(request, db)
    if user is None:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return _render_app_page(
        request,
        "application_form.html",
        {
            "page_title": "Add Application",
            "active_nav": "add_application",
            "breadcrumbs": ["Dashboard", "My Applications", "Add Application"],
            "app_record": None,
        },
        user,
    )


@router.get(
    "/applications/{application_id}",
    summary="Get a single job application by ID (serves HTML detail page to browsers)",
)
def get_application(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Fetch a specific application as HTML (browser) or JSON (API)."""
    if _is_browser_html_request(request):
        user = get_current_user_optional(request, db)
        if user is None:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        record = _get_owned_application(application_id, user.id, db)
        history = (
            db.query(ApplicationStatusHistory)
            .filter(ApplicationStatusHistory.application_id == record.id)
            .order_by(ApplicationStatusHistory.changed_at.desc(), ApplicationStatusHistory.id.desc())
            .all()
        )
        notes = (
            db.query(Note)
            .filter(Note.application_id == record.id, Note.user_id == user.id)
            .order_by(Note.created_at.desc())
            .all()
        )
        interviews = (
            db.query(Interview)
            .filter(Interview.application_id == record.id, Interview.user_id == user.id)
            .order_by(Interview.interview_at.is_(None), Interview.interview_at.asc())
            .all()
        )
        return _render_app_page(
            request,
            "application_detail.html",
            {
                "page_title": f"{record.role} at {record.company}",
                "active_nav": "applications",
                "breadcrumbs": ["Dashboard", "My Applications", record.company],
                "app_record": record,
                "history": history,
                "note_entries": notes,
                "interviews": interviews,
                "allowed_next": sorted(ALLOWED_STATUS_TRANSITIONS.get(record.status, set())),
            },
            user,
        )

    current_user = _auth_from_request(request, db)
    record = _get_owned_application(application_id, current_user.id, db)
    return ApplicationResponse.model_validate(record)


@router.put(
    "/applications/{application_id}",
    response_model=ApplicationResponse,
    summary="Update any field on an existing job application",
)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Application:
    """Update fields on an application owned by the authenticated user, logging status history."""
    application = _get_owned_application(application_id, current_user.id, db)
    updates = payload.model_dump(exclude_unset=True)
    status_change_note = updates.pop("status_change_note", None)
    old_status = application.status

    new_status_val: Optional[str] = None
    if "status" in updates:
        if updates["status"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Field 'status' cannot be null",
            )
        new_status_val = (
            updates["status"].value
            if isinstance(updates["status"], ApplicationStatus)
            else str(updates["status"])
        )
        allowed = ALLOWED_STATUS_TRANSITIONS.get(old_status, set())
        if new_status_val not in allowed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Invalid status transition from '{old_status}' to '{new_status_val}'. "
                    f"Allowed next statuses: {', '.join(sorted(allowed))}."
                ),
            )

    for field, value in updates.items():
        if field in _NON_NULLABLE_UPDATE_FIELDS and value is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{field}' cannot be null",
            )
        if field == "status" and isinstance(value, ApplicationStatus):
            value = value.value
        setattr(application, field, value)

    if "company" in updates and updates["company"]:
        comp = _sync_company_record(db, current_user.id, updates["company"], application.location)
        application.company_id = comp.id

    if new_status_val and new_status_val != old_status:
        db.add(
            ApplicationStatusHistory(
                application_id=application.id,
                previous_status=old_status,
                new_status=new_status_val,
                notes=status_change_note or f"Moved from {old_status} to {new_status_val}",
            )
        )
        log_activity(
            db,
            current_user.id,
            "status_changed",
            "application",
            f"Moved {application.company} ({application.role}) from {old_status.title()} to {new_status_val.title()}.",
            application.id,
        )
    else:
        log_activity(
            db,
            current_user.id,
            "updated_application",
            "application",
            f"Updated {application.company} ({application.role}).",
            application.id,
        )

    db.commit()
    db.refresh(application)
    return application


@router.delete(
    "/applications/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a job application",
)
def delete_application(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete an application owned by the authenticated user."""
    application = _get_owned_application(application_id, current_user.id, db)
    company_name = application.company
    role_name = application.role
    db.delete(application)
    log_activity(
        db,
        current_user.id,
        "deleted_application",
        "application",
        f"Deleted {role_name} at {company_name}.",
    )
    db.commit()


@router.get(
    "/applications/{application_id}/history",
    response_model=list[StatusHistoryResponse],
    summary="Get status change history for an application",
)
def get_application_history(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ApplicationStatusHistory]:
    app = _get_owned_application(application_id, current_user.id, db)
    return (
        db.query(ApplicationStatusHistory)
        .filter(ApplicationStatusHistory.application_id == app.id)
        .order_by(ApplicationStatusHistory.changed_at.desc(), ApplicationStatusHistory.id.desc())
        .all()
    )


@router.post(
    "/api/applications/{application_id}/notes",
    status_code=status.HTTP_201_CREATED,
    summary="Add a timestamped note to an application",
)
def add_application_note(
    application_id: int,
    payload: NoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    app = _get_owned_application(application_id, current_user.id, db)
    note = Note(
        user_id=current_user.id,
        application_id=app.id,
        title=payload.title,
        content=payload.content,
    )
    db.add(note)
    log_activity(
        db,
        current_user.id,
        "added_note",
        "application",
        f"Added a note to {app.company} ({app.role}).",
        app.id,
    )
    db.commit()
    db.refresh(note)
    return {
        "id": note.id,
        "title": note.title,
        "content": note.content,
        "created_at": note.created_at.isoformat(),
    }


@router.delete(
    "/api/notes/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user-owned note",
)
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    db.delete(note)
    db.commit()


@router.get(
    "/stats",
    response_model=StatsResponse,
    summary="Get application counts grouped by core status (full 8-status breakdown at /api/analytics/dashboard)",
)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StatsResponse:
    """Return total and core-status counts using SQL GROUP BY status."""
    rows = (
        db.query(Application.status, func.count(Application.id))
        .filter(Application.user_id == current_user.id)
        .group_by(Application.status)
        .all()
    )

    core_counts = {"applied": 0, "interview": 0, "offer": 0, "rejected": 0}
    total = 0
    for row_status, count in rows:
        total += count
        if row_status in core_counts:
            core_counts[row_status] = count

    return StatsResponse(total=total, **core_counts)
