"""Resume vs Job Description Matcher API (local transparent scoring, no external API)."""

from __future__ import annotations

import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import ResumeMatchHistory, User
from security import validate_resume_upload
from services.activity_service import log_activity
from services.resume_matcher_service import analyze_resume_vs_jd, extract_text_from_resume_bytes
from services.seed_service import ensure_user_profile
from routers.resume_library import owned

router = APIRouter(prefix="/api/matcher", tags=["Resume Matcher"])


@router.post("/analyze", summary="Analyze a resume (upload PDF/DOCX or text) against a job description")
async def analyze_match(
    job_description: str = Form(..., max_length=30000),
    target_role: str = Form(default="Junior Python Developer", max_length=120),
    resume_text: Optional[str] = Form(default=None, max_length=50000),
    use_saved_resume: bool = Form(default=False),
    resume_file: Optional[UploadFile] = File(default=None),
    resume_version_id: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    resume_name = "Pasted Resume"
    final_resume_text = (resume_text or "").strip()

    if resume_version_id is not None:
        version = owned(db, current_user.id, resume_version_id)
        final_resume_text = version.resume_text
        resume_name = version.name
    elif resume_file is not None and resume_file.filename:
        raw = await resume_file.read()
        ext = validate_resume_upload(resume_file.filename, resume_file.content_type, raw)
        final_resume_text = extract_text_from_resume_bytes(raw, ext)
        resume_name = os.path.basename(resume_file.filename)[:180]
    elif use_saved_resume and not final_resume_text:
        profile = ensure_user_profile(db, current_user)
        if not profile.resume_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No saved resume found in your profile. Please paste text or upload a PDF/DOCX.",
            )
        final_resume_text = profile.resume_text
        resume_name = profile.resume_filename or "Saved Profile Resume"

    result = analyze_resume_vs_jd(final_resume_text, job_description, target_role)
    result["resume_name"] = resume_name

    history = ResumeMatchHistory(
        user_id=current_user.id,
        target_role=result["target_role"],
        resume_name=resume_name,
        overall_score=result["overall_score"],
        result_json=json.dumps(result),
    )
    db.add(history)
    db.flush()
    log_activity(
        db,
        current_user.id,
        "ran_resume_match",
        "matcher",
        f"Matched resume against {result['target_role']} ({result['overall_score']}% overlap).",
        history.id,
    )
    db.commit()
    result["history_id"] = history.id
    return result


@router.get("/history", summary="List user's saved resume match analyses")
def get_match_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = (
        db.query(ResumeMatchHistory)
        .filter(ResumeMatchHistory.user_id == current_user.id)
        .order_by(ResumeMatchHistory.created_at.desc())
        .limit(20)
        .all()
    )
    items = []
    for r in rows:
        try:
            parsed = json.loads(r.result_json)
        except ValueError:
            parsed = {}
        items.append(
            {
                "id": r.id,
                "target_role": r.target_role,
                "resume_name": r.resume_name,
                "overall_score": r.overall_score,
                "created_at": r.created_at.isoformat(),
                "matching_count": len(parsed.get("matching_skills", [])),
                "missing_count": len(parsed.get("missing_skills", [])),
                "result": parsed,
            }
        )
    return items


@router.delete("/history/{history_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a match history item")
def delete_match_history(
    history_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    row = (
        db.query(ResumeMatchHistory)
        .filter(ResumeMatchHistory.id == history_id, ResumeMatchHistory.user_id == current_user.id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match history record not found")
    db.delete(row)
    db.commit()
