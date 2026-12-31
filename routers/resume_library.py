"""Private, user-scoped extracted resume text versions (not original files)."""
import os
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import Session
from auth import get_current_user
from database import Base, get_db
from models import User, utcnow
from security import validate_resume_upload
from services.resume_matcher_service import extract_text_from_resume_bytes

class ResumeVersion(Base):
    __tablename__ = "resume_versions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    filename = Column(String(255), nullable=False)
    resume_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

router = APIRouter(prefix="/api/resume-library", tags=["Resume Library"])

def owned(db, user_id, version_id):
    row = db.query(ResumeVersion).filter_by(id=version_id, user_id=user_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Resume version not found")
    return row

def summary(row):
    return {"id": row.id, "name": row.name, "filename": row.filename, "created_at": row.created_at.isoformat()}

@router.get("")
def list_versions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [summary(r) for r in db.query(ResumeVersion).filter_by(user_id=user.id).order_by(ResumeVersion.created_at.desc()).all()]

@router.post("", status_code=201)
async def upload_version(name: str = Form(..., min_length=1, max_length=120), file: UploadFile = File(...),
                         db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    name = name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Version name is required")
    raw = await file.read()
    ext = validate_resume_upload(file.filename or "", file.content_type, raw)
    text = extract_text_from_resume_bytes(raw, ext)
    if not text.strip():
        raise HTTPException(status_code=422, detail="No readable resume text found")
    row = ResumeVersion(user_id=user.id, name=name, filename=os.path.basename(file.filename or "resume")[:255], resume_text=text)
    db.add(row)
    db.commit()
    db.refresh(row)
    return summary(row)

@router.get("/{version_id}")
def get_version(version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = owned(db, user.id, version_id)
    return {**summary(row), "resume_text": row.resume_text}

@router.delete("/{version_id}", status_code=204)
def delete_version(version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = owned(db, user.id, version_id)
    db.delete(row)
    db.commit()
