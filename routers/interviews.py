"""Interview preparation and curated question bank API."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Application, Interview, InterviewQuestion, User, UserQuestionProgress
from schemas import InterviewCreate, InterviewUpdate, QuestionCreate, QuestionProgressUpdate
from services.activity_service import log_activity

router = APIRouter(prefix="/api", tags=["Interviews"])


def _serialize_interview(iv: Interview) -> dict:
    return {
        "id": iv.id,
        "application_id": iv.application_id,
        "company": iv.application.company if iv.application else "",
        "role": iv.application.role if iv.application else "",
        "round_name": iv.round_name,
        "interview_at": iv.interview_at.isoformat() if iv.interview_at else None,
        "mode": iv.mode,
        "company_research": iv.company_research,
        "tech_questions": iv.tech_questions,
        "hr_questions": iv.hr_questions,
        "topics_to_revise": iv.topics_to_revise,
        "questions_to_ask": iv.questions_to_ask,
        "post_feedback": iv.post_feedback,
        "status": iv.status,
    }


@router.get("/interviews", summary="List all interview prep records for current user")
def list_interviews(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    rows = (
        db.query(Interview)
        .filter(Interview.user_id == current_user.id)
        .order_by(Interview.interview_at.is_(None), Interview.interview_at.asc(), Interview.id.desc())
        .all()
    )
    return [_serialize_interview(iv) for iv in rows]


@router.post("/interviews", status_code=status.HTTP_201_CREATED, summary="Create an interview prep record")
def create_interview(
    payload: InterviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    app = (
        db.query(Application)
        .filter(Application.id == payload.application_id, Application.user_id == current_user.id)
        .first()
    )
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    iv = Interview(
        user_id=current_user.id,
        application_id=app.id,
        round_name=payload.round_name,
        interview_at=payload.interview_at,
        mode=payload.mode,
        company_research=payload.company_research,
        tech_questions=payload.tech_questions,
        hr_questions=payload.hr_questions,
        topics_to_revise=payload.topics_to_revise,
        questions_to_ask=payload.questions_to_ask,
        post_feedback=payload.post_feedback,
        status=payload.status,
    )
    if payload.interview_at and not app.interview_date:
        app.interview_date = payload.interview_at

    db.add(iv)
    db.flush()
    log_activity(
        db,
        current_user.id,
        "scheduled_interview",
        "interview",
        f"Scheduled {iv.round_name} prep for {app.company}.",
        iv.id,
    )
    db.commit()
    db.refresh(iv)
    return _serialize_interview(iv)


@router.put("/interviews/{interview_id}", summary="Update an interview prep record")
def update_interview(
    interview_id: int,
    payload: InterviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    iv = (
        db.query(Interview)
        .filter(Interview.id == interview_id, Interview.user_id == current_user.id)
        .first()
    )
    if iv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview record not found")

    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(iv, key, val)
    db.commit()
    db.refresh(iv)
    return _serialize_interview(iv)


@router.delete("/interviews/{interview_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an interview")
def delete_interview(
    interview_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    iv = (
        db.query(Interview)
        .filter(Interview.id == interview_id, Interview.user_id == current_user.id)
        .first()
    )
    if iv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview record not found")
    db.delete(iv)
    db.commit()


# ---------------------------------------------------------------------------
# Question Bank (built-in shared + user-private custom questions)
# ---------------------------------------------------------------------------


@router.get("/interview-questions", summary="List built-in and custom interview questions")
def list_questions(
    topic: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    query = db.query(InterviewQuestion).filter(
        or_(InterviewQuestion.user_id.is_(None), InterviewQuestion.user_id == current_user.id)
    )
    if topic and topic.strip() and topic.lower() != "all":
        query = query.filter(InterviewQuestion.topic == topic.strip())
    if difficulty and difficulty.strip() and difficulty.lower() != "all":
        query = query.filter(InterviewQuestion.difficulty == difficulty.strip())

    rows = query.order_by(InterviewQuestion.topic.asc(), InterviewQuestion.id.asc()).all()
    progress_map = {
        p.question_id: p
        for p in db.query(UserQuestionProgress)
        .filter(UserQuestionProgress.user_id == current_user.id)
        .all()
    }
    return [
        {
            "id": q.id,
            "is_custom": q.user_id is not None,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "question": q.question,
            "answer": q.answer,
            "example": q.example,
            "is_practiced": progress_map[q.id].is_practiced if q.id in progress_map else False,
            "user_notes": (progress_map[q.id].user_notes or "") if q.id in progress_map else "",
        }
        for q in rows
    ]


@router.post("/interview-questions", status_code=status.HTTP_201_CREATED, summary="Add a custom question")
def create_question(
    payload: QuestionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    q = InterviewQuestion(
        user_id=current_user.id,
        topic=payload.topic.strip(),
        difficulty=payload.difficulty.strip(),
        question=payload.question.strip(),
        answer=payload.answer.strip(),
        example=payload.example.strip() if payload.example else None,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return {
        "id": q.id,
        "is_custom": True,
        "topic": q.topic,
        "difficulty": q.difficulty,
        "question": q.question,
        "answer": q.answer,
        "example": q.example,
        "is_practiced": q.is_practiced,
        "user_notes": q.user_notes or "",
    }


@router.put("/interview-questions/{question_id}", summary="Update practiced state or notes on a question")
def update_question_progress(
    question_id: int,
    payload: QuestionProgressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    q = (
        db.query(InterviewQuestion)
        .filter(
            InterviewQuestion.id == question_id,
            or_(InterviewQuestion.user_id.is_(None), InterviewQuestion.user_id == current_user.id),
        )
        .first()
    )
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    prog = (
        db.query(UserQuestionProgress)
        .filter(
            UserQuestionProgress.user_id == current_user.id,
            UserQuestionProgress.question_id == q.id,
        )
        .first()
    )
    if prog is None:
        prog = UserQuestionProgress(user_id=current_user.id, question_id=q.id, is_practiced=False)
        db.add(prog)
    if payload.is_practiced is not None:
        prog.is_practiced = payload.is_practiced
    if payload.user_notes is not None:
        prog.user_notes = payload.user_notes
    db.commit()
    return {"id": q.id, "is_practiced": prog.is_practiced, "user_notes": prog.user_notes or ""}


@router.delete("/interview-questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a custom question")
def delete_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    q = (
        db.query(InterviewQuestion)
        .filter(InterviewQuestion.id == question_id, InterviewQuestion.user_id == current_user.id)
        .first()
    )
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom question not found")
    db.delete(q)
    db.commit()
