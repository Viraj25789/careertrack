"""Profile Intelligence, Skills Management, and Learning Plan API."""

from __future__ import annotations

import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import LearningTask, Skill, User, UserSkill
from schemas import LearningTaskCreate, LearningTaskUpdate, ProfileUpdateRequest, UserSkillUpsert
from security import validate_resume_upload
from services.activity_service import log_activity
from services.intelligence_service import analyze_profile_intelligence, compute_skills_gap
from services.resume_matcher_service import extract_text_from_resume_bytes
from services.seed_service import apply_starter_profile, ensure_user_profile

router = APIRouter(prefix="/api", tags=["Profile Intelligence & Skills"])


@router.get("/profile/intelligence", summary="Full Profile Intelligence analysis")
def get_profile_intelligence(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    profile = ensure_user_profile(db, current_user)
    return analyze_profile_intelligence(db, current_user, profile)


@router.put("/profile", summary="Update editable career profile fields")
def update_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    profile = ensure_user_profile(db, current_user)
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip() or current_user.username
    for field in ("headline", "bio", "location", "phone", "github_url", "linkedin_url", "portfolio_url", "resume_text"):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val.strip() or None)

    if payload.education is not None:
        profile.education_json = json.dumps(payload.education)
    if payload.experience is not None:
        profile.experience_json = json.dumps(payload.experience)
    if payload.projects is not None:
        profile.projects_json = json.dumps(payload.projects)
    if payload.certifications is not None:
        profile.certifications_json = json.dumps(payload.certifications)
    if payload.career_preferences is not None:
        profile.career_preferences_json = json.dumps(payload.career_preferences)

    log_activity(db, current_user.id, "updated_profile", "profile", "Updated career profile.", profile.id)
    db.commit()
    db.refresh(profile)
    return analyze_profile_intelligence(db, current_user, profile)


@router.post("/profile/load-starter", summary="Load Viraj Parmar editable starter profile (no fake apps)")
def load_starter_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    profile = apply_starter_profile(db, current_user)
    log_activity(db, current_user.id, "loaded_starter_profile", "profile", "Loaded editable starter profile.", profile.id)
    db.commit()
    return analyze_profile_intelligence(db, current_user, profile)


@router.post("/profile/resume", summary="Upload PDF/DOCX resume and store extracted text privately")
async def upload_profile_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    raw = await file.read()
    ext = validate_resume_upload(file.filename or "", file.content_type, raw)
    extracted = extract_text_from_resume_bytes(raw, ext)

    profile = ensure_user_profile(db, current_user)
    profile.resume_filename = os.path.basename(file.filename or f"resume{ext}")[:200]
    profile.resume_text = extracted
    log_activity(
        db,
        current_user.id,
        "uploaded_resume",
        "profile",
        f"Uploaded resume ({profile.resume_filename}).",
        profile.id,
    )
    db.commit()
    return {
        "resume_filename": profile.resume_filename,
        "characters_extracted": len(extracted),
        "message": "Resume parsed and saved securely to your profile.",
    }


# ---------------------------------------------------------------------------
# Skills CRUD
# ---------------------------------------------------------------------------


@router.get("/skills/catalog", summary="List canonical skills catalog")
def list_skills_catalog(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = db.query(Skill).order_by(Skill.category.asc(), Skill.name.asc()).all()
    return [{"id": s.id, "name": s.name, "category": s.category} for s in rows]


@router.post("/skills", status_code=status.HTTP_201_CREATED, summary="Add or update a user skill")
def upsert_user_skill(
    payload: UserSkillUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    clean_name = payload.skill_name.strip()
    skill = db.query(Skill).filter(Skill.name.ilike(clean_name)).first()
    if skill is None:
        skill = Skill(name=clean_name, category=payload.category.strip() or "Technical")
        db.add(skill)
        db.flush()

    us = (
        db.query(UserSkill)
        .filter(UserSkill.user_id == current_user.id, UserSkill.skill_id == skill.id)
        .first()
    )
    if us is None:
        us = UserSkill(
            user_id=current_user.id,
            skill_id=skill.id,
            self_level=payload.self_level,
            target_level=payload.target_level,
            user_confirmed=payload.user_confirmed,
            evidence_projects=payload.evidence_projects,
            needs_verification=payload.needs_verification,
        )
        db.add(us)
    else:
        us.self_level = payload.self_level
        us.target_level = payload.target_level
        us.user_confirmed = payload.user_confirmed
        us.evidence_projects = payload.evidence_projects
        us.needs_verification = payload.needs_verification

    db.commit()
    db.refresh(us)
    return {
        "id": us.id,
        "name": skill.name,
        "category": skill.category,
        "self_level": us.self_level,
        "target_level": us.target_level,
        "user_confirmed": us.user_confirmed,
        "evidence_projects": us.evidence_projects or "",
        "needs_verification": us.needs_verification,
    }


@router.delete("/skills/{user_skill_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a user skill")
def delete_user_skill(
    user_skill_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    us = (
        db.query(UserSkill)
        .filter(UserSkill.id == user_skill_id, UserSkill.user_id == current_user.id)
        .first()
    )
    if us is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill entry not found")
    db.delete(us)
    db.commit()


# ---------------------------------------------------------------------------
# Skills Gap & Learning Plan
# ---------------------------------------------------------------------------


@router.get("/skills-gap", summary="Compare user skills against target role and saved job descriptions")
def get_skills_gap(
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return compute_skills_gap(db, current_user, target_role)


@router.post("/learning-tasks", status_code=status.HTTP_201_CREATED, summary="Create a learning plan task")
def create_learning_task(
    payload: LearningTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    task = LearningTask(
        user_id=current_user.id,
        skill_name=payload.skill_name.strip(),
        current_level=payload.current_level,
        target_level=payload.target_level,
        priority=payload.priority if payload.priority in {"High", "Medium", "Low"} else "Medium",
        resource_url=payload.resource_url,
        practice_task=payload.practice_task,
        status=payload.status if payload.status in {"todo", "in_progress", "done"} else "todo",
        due_date=payload.due_date,
    )
    db.add(task)
    db.flush()
    log_activity(db, current_user.id, "added_learning_task", "learning", f"Added study task for {task.skill_name}.", task.id)
    db.commit()
    db.refresh(task)
    return {
        "id": task.id,
        "skill_name": task.skill_name,
        "current_level": task.current_level,
        "target_level": task.target_level,
        "priority": task.priority,
        "resource_url": task.resource_url,
        "practice_task": task.practice_task,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
    }


@router.put("/learning-tasks/{task_id}", summary="Update a learning plan task")
def update_learning_task(
    task_id: int,
    payload: LearningTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    task = (
        db.query(LearningTask)
        .filter(LearningTask.id == task_id, LearningTask.user_id == current_user.id)
        .first()
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning task not found")
    for key, val in payload.model_dump(exclude_unset=True).items():
        if key == "priority" and val not in {"High", "Medium", "Low"}:
            continue
        if key == "status" and val not in {"todo", "in_progress", "done"}:
            continue
        setattr(task, key, val)
    db.commit()
    db.refresh(task)
    return {
        "id": task.id,
        "skill_name": task.skill_name,
        "current_level": task.current_level,
        "target_level": task.target_level,
        "priority": task.priority,
        "resource_url": task.resource_url,
        "practice_task": task.practice_task,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
    }


@router.delete("/learning-tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a learning task")
def delete_learning_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    task = (
        db.query(LearningTask)
        .filter(LearningTask.id == task_id, LearningTask.user_id == current_user.id)
        .first()
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning task not found")
    db.delete(task)
    db.commit()
