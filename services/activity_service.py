"""Helper for recording user-private activity events."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from models import ActivityLog


def log_activity(
    db: Session,
    user_id: int,
    action: str,
    entity_type: str,
    description: str,
    entity_id: Optional[int] = None,
) -> None:
    """Append an activity log entry inside the current session."""
    entry = ActivityLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description[:400],
    )
    db.add(entry)
