"""Calendar events and Reminders API."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Application, Interview, LearningTask, Reminder, User
from schemas import ReminderCreate, ReminderUpdate
from services.activity_service import log_activity

router = APIRouter(prefix="/api", tags=["Calendar & Reminders"])


def _ensure_tz(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _serialize_reminder(r: Reminder) -> dict:
    now = datetime.now(timezone.utc)
    due = _ensure_tz(r.due_at)
    return {
        "id": r.id,
        "title": r.title,
        "reminder_type": r.reminder_type,
        "due_at": due.isoformat(),
        "is_completed": r.is_completed,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "overdue": (not r.is_completed) and (due < now),
        "application_id": r.application_id,
        "company": r.application.company if r.application else None,
        "notes": r.notes or "",
    }


@router.get("/reminders", summary="List reminders for current user")
def list_reminders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = (
        db.query(Reminder)
        .filter(Reminder.user_id == current_user.id)
        .order_by(Reminder.is_completed.asc(), Reminder.due_at.asc())
        .all()
    )
    return [_serialize_reminder(r) for r in rows]


@router.post("/reminders", status_code=status.HTTP_201_CREATED, summary="Create a reminder")
def create_reminder(
    payload: ReminderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    if payload.application_id is not None:
        app = (
            db.query(Application)
            .filter(Application.id == payload.application_id, Application.user_id == current_user.id)
            .first()
        )
        if app is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked application not found.")

    r = Reminder(
        user_id=current_user.id,
        application_id=payload.application_id,
        title=payload.title,
        reminder_type=payload.reminder_type,
        due_at=_ensure_tz(payload.due_at),
        notes=payload.notes,
    )
    db.add(r)
    db.flush()
    log_activity(db, current_user.id, "added_reminder", "reminder", f"Added reminder: {r.title}.", r.id)
    db.commit()
    db.refresh(r)
    return _serialize_reminder(r)


@router.put("/reminders/{reminder_id}", summary="Update, complete, or reschedule a reminder")
def update_reminder(
    reminder_id: int,
    payload: ReminderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    r = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id).first()
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")

    updates = payload.model_dump(exclude_unset=True)
    if "due_at" in updates and updates["due_at"] is not None:
        updates["due_at"] = _ensure_tz(updates["due_at"])
    if "is_completed" in updates:
        updates["completed_at"] = datetime.now(timezone.utc) if updates["is_completed"] else None

    for key, val in updates.items():
        setattr(r, key, val)

    db.commit()
    db.refresh(r)
    return _serialize_reminder(r)


@router.delete("/reminders/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a reminder")
def delete_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    r = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id).first()
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    db.delete(r)
    db.commit()


@router.get("/calendar/events", summary="Unified calendar events across interviews, follow-ups, deadlines & study tasks")
def get_calendar_events(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    now = datetime.now(timezone.utc)
    events: list[dict] = []

    # 1. Explicit reminders
    for r in db.query(Reminder).filter(Reminder.user_id == current_user.id).all():
        due = _ensure_tz(r.due_at)
        events.append(
            {
                "id": f"rem-{r.id}",
                "raw_id": r.id,
                "source": "reminder",
                "title": r.title,
                "type": r.reminder_type,
                "date": due.date().isoformat(),
                "datetime": due.isoformat(),
                "is_completed": r.is_completed,
                "overdue": (not r.is_completed) and (due < now),
                "company": r.application.company if r.application else None,
                "href": f"/applications/{r.application_id}" if r.application_id else "/calendar",
            }
        )

    # 2. Interviews
    for iv in db.query(Interview).filter(Interview.user_id == current_user.id, Interview.interview_at.isnot(None)).all():
        dt = _ensure_tz(iv.interview_at)
        events.append(
            {
                "id": f"iv-{iv.id}",
                "raw_id": iv.id,
                "source": "interview",
                "title": f"{iv.round_name} — {iv.application.company if iv.application else 'Interview'}",
                "type": "interview",
                "date": dt.date().isoformat(),
                "datetime": dt.isoformat(),
                "is_completed": iv.status == "completed",
                "overdue": (iv.status == "scheduled") and (dt < now),
                "company": iv.application.company if iv.application else None,
                "href": "/interviews",
            }
        )

    # 3. Application follow-up dates and deadlines
    today = now.date()
    for app in db.query(Application).filter(Application.user_id == current_user.id).all():
        if app.status in {"offer", "rejected", "withdrawn"}:
            continue
        if app.next_follow_up_date:
            events.append(
                {
                    "id": f"fu-{app.id}",
                    "raw_id": app.id,
                    "source": "follow_up",
                    "title": f"Follow up: {app.company} ({app.role})",
                    "type": "follow_up",
                    "date": app.next_follow_up_date.isoformat(),
                    "datetime": f"{app.next_follow_up_date.isoformat()}T09:00:00+00:00",
                    "is_completed": False,
                    "overdue": app.next_follow_up_date < today,
                    "company": app.company,
                    "href": f"/applications/{app.id}",
                }
            )
        if app.deadline_date:
            events.append(
                {
                    "id": f"dl-{app.id}",
                    "raw_id": app.id,
                    "source": "deadline",
                    "title": f"Deadline: {app.company} ({app.role})",
                    "type": "deadline",
                    "date": app.deadline_date.isoformat(),
                    "datetime": f"{app.deadline_date.isoformat()}T23:59:00+00:00",
                    "is_completed": app.status not in {"interested", "saved"},
                    "overdue": (app.status in {"interested", "saved"}) and (app.deadline_date < today),
                    "company": app.company,
                    "href": f"/applications/{app.id}",
                }
            )

    # 4. Learning tasks with due dates
    for task in db.query(LearningTask).filter(LearningTask.user_id == current_user.id, LearningTask.due_date.isnot(None)).all():
        events.append(
            {
                "id": f"lt-{task.id}",
                "raw_id": task.id,
                "source": "study",
                "title": f"Study: {task.skill_name}",
                "type": "study",
                "date": task.due_date.isoformat(),
                "datetime": f"{task.due_date.isoformat()}T18:00:00+00:00",
                "is_completed": task.status == "done",
                "overdue": (task.status != "done") and (task.due_date < today),
                "company": None,
                "href": "/skills",
            }
        )

    events.sort(key=lambda e: e["datetime"])
    return events
