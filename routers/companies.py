"""Company management API scoped strictly to the authenticated user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Application, Company, User
from schemas import CompanyCreate, CompanyUpdate
from services.activity_service import log_activity

router = APIRouter(prefix="/api/companies", tags=["Companies"])


def _serialize_company(c: Company, app_count: int) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "website": c.website,
        "industry": c.industry,
        "location": c.location,
        "size": c.size,
        "notes": c.notes,
        "application_count": app_count,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("", summary="List tracked companies with application counts")
def list_companies(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    companies = (
        db.query(Company)
        .filter(Company.user_id == current_user.id)
        .order_by(func.lower(Company.name).asc())
        .all()
    )
    counts = dict(
        db.query(Application.company_id, func.count(Application.id))
        .filter(Application.user_id == current_user.id, Application.company_id.isnot(None))
        .group_by(Application.company_id)
        .all()
    )
    return [_serialize_company(c, counts.get(c.id, 0)) for c in companies]


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a tracked company")
def create_company(
    payload: CompanyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    existing = (
        db.query(Company)
        .filter(Company.user_id == current_user.id, func.lower(Company.name) == payload.name.lower())
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A company with this name already exists in your workspace.",
        )
    company = Company(
        user_id=current_user.id,
        name=payload.name,
        website=payload.website,
        industry=payload.industry,
        location=payload.location,
        size=payload.size,
        notes=payload.notes,
    )
    db.add(company)
    db.flush()
    log_activity(db, current_user.id, "added_company", "company", f"Added company {company.name}.", company.id)
    db.commit()
    db.refresh(company)
    return _serialize_company(company, 0)


@router.put("/{company_id}", summary="Update a tracked company")
def update_company(
    company_id: int,
    payload: CompanyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    company = db.query(Company).filter(Company.id == company_id, Company.user_id == current_user.id).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Company name cannot be empty.")

    if "name" in updates and updates["name"].lower() != company.name.lower():
        conflict = (
            db.query(Company)
            .filter(
                Company.user_id == current_user.id,
                func.lower(Company.name) == updates["name"].lower(),
                Company.id != company.id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Another company already uses that name.")

    for key, val in updates.items():
        setattr(company, key, val)

    db.commit()
    db.refresh(company)
    app_count = db.query(Application).filter(Application.company_id == company.id).count()
    return _serialize_company(company, app_count)


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a tracked company")
def delete_company(
    company_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    company = db.query(Company).filter(Company.id == company_id, Company.user_id == current_user.id).first()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    db.delete(company)
    db.commit()
