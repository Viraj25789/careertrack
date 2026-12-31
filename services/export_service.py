"""Safe CSV and PDF report exports scoped strictly to the authenticated user."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from models import Application, User
from security import sanitize_csv_cell
from services.analytics_service import build_dashboard_analytics


def generate_applications_csv(db: Session, user: User) -> str:
    """Export only the authenticated user's applications with formula injection protection."""
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.applied_date.desc(), Application.id.desc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    headers = [
        "ID", "Company", "Role", "Status", "Applied Date", "Location",
        "Work Mode", "Employment Type", "Category", "Salary Range",
        "Experience Req", "Source", "Recruiter Name", "Recruiter Email",
        "Next Follow-up", "Deadline", "Resume Version", "Job URL", "Notes",
    ]
    writer.writerow(headers)

    for a in apps:
        writer.writerow(
            [
                sanitize_csv_cell(a.id),
                sanitize_csv_cell(a.company),
                sanitize_csv_cell(a.role),
                sanitize_csv_cell(a.status),
                sanitize_csv_cell(a.applied_date.isoformat() if a.applied_date else ""),
                sanitize_csv_cell(a.location),
                sanitize_csv_cell(a.work_mode),
                sanitize_csv_cell(a.employment_type),
                sanitize_csv_cell(a.category),
                sanitize_csv_cell(a.salary_range),
                sanitize_csv_cell(a.experience_req),
                sanitize_csv_cell(a.source),
                sanitize_csv_cell(a.recruiter_name),
                sanitize_csv_cell(a.recruiter_email),
                sanitize_csv_cell(a.next_follow_up_date.isoformat() if a.next_follow_up_date else ""),
                sanitize_csv_cell(a.deadline_date.isoformat() if a.deadline_date else ""),
                sanitize_csv_cell(a.resume_version),
                sanitize_csv_cell(a.job_link),
                sanitize_csv_cell((a.notes or "").replace("\r\n", " ").replace("\n", " ")),
            ]
        )

    return buffer.getvalue()


def generate_summary_pdf(db: Session, user: User) -> bytes:
    """Generate a clean, reliable PDF career search report using ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    analytics = build_dashboard_analytics(db, user)
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.applied_date.desc(), Application.id.desc())
        .all()
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title="CareerTrack Job Search Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CTTitle",
        parent=styles["Heading1"],
        fontSize=20,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "CTSub",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "CTH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#4F46E5"),
        spaceBefore=12,
        spaceAfter=6,
    )

    s = analytics["summary"]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story = [
        Paragraph("CareerTrack — Job Search Summary Report", title_style),
        Paragraph(f"Account: {user.full_name or user.username} | Generated: {generated_at}", sub_style),
        Paragraph("Executive Summary", h2_style),
    ]

    summary_data = [
        ["Metric", "Value", "Metric", "Value"],
        ["Total Applications", str(s["total"]), "Offers Received", str(s["offers"])],
        ["Applied This Month", str(s["this_month"]), "Rejections", str(s["rejections"])],
        ["Interviews Scheduled", str(s["interviews_scheduled"]), "Pending Follow-ups", str(s["pending_follow_ups"])],
        ["Interview Conversion", f"{s['interview_conversion_rate']}%", "App-to-Interview Ratio", str(s["app_to_interview_ratio"])],
    ]
    summary_table = Table(summary_data, colWidths=[4.6 * cm, 3.6 * cm, 4.6 * cm, 3.6 * cm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)

    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("Applications by Status", h2_style))
    status_rows = [["Status", "Count"]]
    for status_name, cnt in analytics["status_counts"].items():
        status_rows.append([status_name.title(), str(cnt)])
    st_table = Table(status_rows, colWidths=[8 * cm, 4 * cm])
    st_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(st_table)

    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph(f"Recent Applications ({min(len(apps), 25)} shown)", h2_style))
    if apps:
        app_rows = [["Company", "Role", "Status", "Applied", "Location"]]
        for a in apps[:25]:
            app_rows.append(
                [
                    (a.company or "")[:28],
                    (a.role or "")[:32],
                    (a.status or "").title(),
                    a.applied_date.isoformat() if a.applied_date else "",
                    (a.location or "—")[:20],
                ]
            )
        app_table = Table(app_rows, colWidths=[4.2 * cm, 4.8 * cm, 2.3 * cm, 2.4 * cm, 3.0 * cm])
        app_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(app_table)
    else:
        story.append(Paragraph("No job applications logged yet for this account.", styles["Normal"]))

    doc.build(story)
    return buffer.getvalue()
