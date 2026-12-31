"""Real SQL-backed dashboard analytics and reporting service."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import ActivityLog, Application, ApplicationStatus, Interview, Reminder, User


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def build_dashboard_analytics(db: Session, user: User) -> dict[str, Any]:
    """Compute all dashboard KPIs, charts, reminders, and actions from real DB rows."""
    today = _today_utc()
    month_start = today.replace(day=1)

    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.applied_date.desc(), Application.id.desc())
        .all()
    )

    total = len(apps)
    status_counts = {s.value: 0 for s in ApplicationStatus}
    apps_this_month = 0
    location_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    monthly_counts: dict[str, int] = defaultdict(int)
    weekly_counts: dict[str, int] = defaultdict(int)

    upcoming_follow_ups = []
    overdue_follow_ups = []

    for app in apps:
        if app.status in status_counts:
            status_counts[app.status] += 1

        if app.applied_date and app.applied_date >= month_start:
            apps_this_month += 1

        loc = (app.location or "Not specified").strip() or "Not specified"
        location_counter[loc] += 1

        cat = (app.category or "Uncategorized").strip() or "Uncategorized"
        category_counter[cat] += 1

        if app.applied_date:
            month_key = app.applied_date.strftime("%Y-%m")
            monthly_counts[month_key] += 1
            iso_year, iso_week, _ = app.applied_date.isocalendar()
            weekly_counts[f"{iso_year}-W{iso_week:02d}"] += 1

        if app.next_follow_up_date and app.status not in {"offer", "rejected", "withdrawn"}:
            item = {
                "id": app.id,
                "company": app.company,
                "role": app.role,
                "status": app.status,
                "due_date": app.next_follow_up_date.isoformat(),
                "overdue": app.next_follow_up_date < today,
            }
            if app.next_follow_up_date < today:
                overdue_follow_ups.append(item)
            else:
                upcoming_follow_ups.append(item)

    upcoming_follow_ups.sort(key=lambda x: x["due_date"])
    overdue_follow_ups.sort(key=lambda x: x["due_date"])

    # Pending reminders from reminders table
    now_utc = datetime.now(timezone.utc)
    open_reminders = (
        db.query(Reminder)
        .filter(Reminder.user_id == user.id, Reminder.is_completed.is_(False))
        .order_by(Reminder.due_at.asc())
        .all()
    )
    overdue_reminders_count = sum(
        1 for r in open_reminders if r.due_at.replace(tzinfo=timezone.utc) < now_utc
    )

    # Upcoming interviews
    interviews = (
        db.query(Interview)
        .filter(Interview.user_id == user.id)
        .order_by(Interview.interview_at.asc())
        .all()
    )
    upcoming_interviews = []
    for iv in interviews:
        if iv.status == "scheduled" and iv.interview_at is not None:
            iv_dt = iv.interview_at.replace(tzinfo=timezone.utc) if iv.interview_at.tzinfo is None else iv.interview_at
            if iv_dt >= now_utc - timedelta(hours=2):
                upcoming_interviews.append(
                    {
                        "id": iv.id,
                        "application_id": iv.application_id,
                        "company": iv.application.company if iv.application else "Unknown",
                        "role": iv.application.role if iv.application else "",
                        "round_name": iv.round_name,
                        "mode": iv.mode or "Video Call",
                        "interview_at": iv_dt.isoformat(),
                    }
                )

    # Applications reached interview stage (status history or current status)
    interviews_reached = (
        status_counts["interview"] + status_counts["offer"]
    )
    submitted_pool = (
        total - status_counts["interested"] - status_counts["saved"]
    )
    interview_conversion_rate = (
        round((interviews_reached / submitted_pool) * 100, 1) if submitted_pool > 0 else 0.0
    )
    app_to_interview_ratio = (
        f"{round(submitted_pool / interviews_reached, 1)}:1"
        if interviews_reached > 0
        else "N/A"
    )

    # Build chronological last 6 months series (real counts only)
    month_labels = []
    month_values = []
    cursor_year, cursor_month = today.year, today.month
    pairs = []
    for _ in range(6):
        pairs.append((cursor_year, cursor_month))
        cursor_month -= 1
        if cursor_month == 0:
            cursor_month = 12
            cursor_year -= 1
    for y, m in reversed(pairs):
        key = f"{y}-{m:02d}"
        month_labels.append(date(y, m, 1).strftime("%b %Y"))
        month_values.append(monthly_counts.get(key, 0))

    # Build chronological last 8 weeks series
    week_labels = []
    week_values = []
    for offset in range(7, -1, -1):
        day = today - timedelta(days=offset * 7)
        iy, iw, _ = day.isocalendar()
        key = f"{iy}-W{iw:02d}"
        week_labels.append(f"W{iw}")
        week_values.append(weekly_counts.get(key, 0))

    # Recent activity
    activity_rows = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(8)
        .all()
    )
    recent_activity = [
        {
            "action": a.action,
            "entity_type": a.entity_type,
            "description": a.description,
            "created_at": a.created_at.isoformat(),
        }
        for a in activity_rows
    ]

    # Dynamic recommended next actions derived strictly from real state
    next_actions: list[dict[str, str]] = []
    if total == 0:
        next_actions.append(
            {
                "title": "Add your first job application",
                "detail": "Log a role you've saved or applied to so analytics, reminders, and status tracking activate.",
                "href": "/applications/new",
                "tone": "primary",
            }
        )
    if overdue_follow_ups:
        next_actions.append(
            {
                "title": f"Send {len(overdue_follow_ups)} overdue follow-up(s)",
                "detail": f"Start with {overdue_follow_ups[0]['company']} ({overdue_follow_ups[0]['role']}).",
                "href": f"/applications/{overdue_follow_ups[0]['id']}",
                "tone": "danger",
            }
        )
    if upcoming_interviews:
        next_actions.append(
            {
                "title": f"Prepare for {upcoming_interviews[0]['company']} interview",
                "detail": f"{upcoming_interviews[0]['round_name']} scheduled soon.",
                "href": "/interviews",
                "tone": "warning",
            }
        )
    if overdue_reminders_count > 0:
        next_actions.append(
            {
                "title": f"Review {overdue_reminders_count} overdue reminder(s)",
                "detail": "Mark completed or reschedule in Calendar.",
                "href": "/calendar",
                "tone": "warning",
            }
        )
    if total > 0 and all(not a.job_description for a in apps):
        next_actions.append(
            {
                "title": "Save job descriptions with your applications",
                "detail": "Saved JDs power your real Skills Gap demand analysis.",
                "href": "/applications",
                "tone": "info",
            }
        )
    if not next_actions:
        next_actions.append(
            {
                "title": "Run Resume vs Job Matcher on your next target role",
                "detail": "Verify keyword overlap and interview prep focus areas before applying.",
                "href": "/matcher",
                "tone": "primary",
            }
        )

    pending_follow_ups_total = len(overdue_follow_ups) + len(upcoming_follow_ups)

    return {
        "has_data": total > 0,
        "summary": {
            "total": total,
            "this_month": apps_this_month,
            "interviews_scheduled": len(upcoming_interviews) if upcoming_interviews else status_counts["interview"],
            "offers": status_counts["offer"],
            "rejections": status_counts["rejected"],
            "pending_follow_ups": pending_follow_ups_total,
            "overdue_reminders": overdue_reminders_count,
            "interview_conversion_rate": interview_conversion_rate,
            "app_to_interview_ratio": app_to_interview_ratio,
        },
        "status_counts": status_counts,
        "charts": {
            "by_status": {
                "labels": [s.title() for s in status_counts.keys()],
                "keys": list(status_counts.keys()),
                "values": list(status_counts.values()),
            },
            "monthly_trend": {"labels": month_labels, "values": month_values},
            "weekly_trend": {"labels": week_labels, "values": week_values},
            "by_location": {
                "labels": [k for k, _ in location_counter.most_common(6)],
                "values": [v for _, v in location_counter.most_common(6)],
            },
            "by_category": {
                "labels": [k for k, _ in category_counter.most_common(6)],
                "values": [v for _, v in category_counter.most_common(6)],
            },
        },
        "recent_applications": [
            {
                "id": a.id,
                "company": a.company,
                "role": a.role,
                "status": a.status,
                "location": a.location or "—",
                "work_mode": a.work_mode or "—",
                "applied_date": a.applied_date.isoformat() if a.applied_date else "",
            }
            for a in apps[:6]
        ],
        "upcoming_interviews": upcoming_interviews[:5],
        "follow_up_reminders": (overdue_follow_ups + upcoming_follow_ups)[:6],
        "recent_activity": recent_activity,
        "recommended_actions": next_actions[:4],
    }
