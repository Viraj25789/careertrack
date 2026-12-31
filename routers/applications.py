from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Application, ApplicationStatus, User
from schemas import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    StatsResponse,
)

router = APIRouter(tags=["Applications"])

_NON_NULLABLE_UPDATE_FIELDS = {"company", "role", "status", "applied_date"}


def _get_owned_application(
    application_id: int,
    user_id: int,
    db: Session,
) -> Application:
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
    application = Application(
        user_id=current_user.id,
        company=payload.company,
        role=payload.role,
        status=payload.status.value,
        applied_date=payload.applied_date,
        job_link=payload.job_link,
        notes=payload.notes,
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


@router.get(
    "/applications",
    response_model=list[ApplicationResponse],
    summary="List your job applications with optional status filter and company search",
)
def list_applications(
    status_filter: Optional[ApplicationStatus] = Query(
        default=None,
        alias="status",
        description="Filter by status: applied, interview, offer, or rejected",
    ),
    company: Optional[str] = Query(
        default=None,
        description="Case-insensitive partial match on company name",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Application]:
    """Return all job applications owned by the authenticated user."""
    query = db.query(Application).filter(Application.user_id == current_user.id)

    if status_filter is not None:
        query = query.filter(Application.status == status_filter.value)

    if company is not None and company.strip():
        query = query.filter(Application.company.ilike(f"%{company.strip()}%"))

    return query.order_by(Application.applied_date.desc(), Application.id.desc()).all()


@router.get(
    "/applications/{application_id}",
    response_model=ApplicationResponse,
    summary="Get a single job application by ID",
)
def get_application(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Application:
    """Fetch a specific application owned by the authenticated user."""
    return _get_owned_application(application_id, current_user.id, db)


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
    """Update fields on an application owned by the authenticated user."""
    application = _get_owned_application(application_id, current_user.id, db)
    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
        if field in _NON_NULLABLE_UPDATE_FIELDS and value is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{field}' cannot be null",
            )
        if field == "status" and isinstance(value, ApplicationStatus):
            value = value.value
        setattr(application, field, value)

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
    db.delete(application)
    db.commit()


@router.get(
    "/stats",
    response_model=StatsResponse,
    summary="Get application counts grouped by status",
)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StatsResponse:
    """Return total and per-status counts using SQL GROUP BY status."""
    rows = (
        db.query(Application.status, func.count(Application.id))
        .filter(Application.user_id == current_user.id)
        .group_by(Application.status)
        .all()
    )

    counts = {app_status.value: 0 for app_status in ApplicationStatus}
    for row_status, count in rows:
        if row_status in counts:
            counts[row_status] = count

    total = sum(counts.values())
    return StatsResponse(total=total, **counts)
