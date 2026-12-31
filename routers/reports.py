"""Analytics, Reports, CSV export, and PDF report API."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import User
from services.analytics_service import build_dashboard_analytics
from services.export_service import generate_applications_csv, generate_summary_pdf

router = APIRouter(prefix="/api", tags=["Analytics & Reports"])


@router.get("/analytics/dashboard", summary="Full dashboard analytics calculated from real DB rows")
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return build_dashboard_analytics(db, current_user)


@router.get("/reports/summary", summary="Structured job search summary report")
def get_reports_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    data = build_dashboard_analytics(db, current_user)
    data["generated_at"] = datetime.now(timezone.utc).isoformat()
    data["account"] = current_user.full_name or current_user.username
    return data


@router.get("/reports/export/csv", summary="Export authenticated user's applications as CSV")
def export_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    csv_content = generate_applications_csv(db, current_user)
    filename = f"careertrack_applications_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/reports/export/pdf", summary="Export authenticated user's job search report as PDF")
def export_pdf(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    pdf_bytes = generate_summary_pdf(db, current_user)
    filename = f"careertrack_report_{datetime.now(timezone.utc).strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
