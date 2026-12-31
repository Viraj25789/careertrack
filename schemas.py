"""Pydantic v2 request and response schemas for CareerTrack API."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from models import ApplicationStatus
from security import validate_safe_url

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _strip_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty or whitespace")
    return cleaned


def _clean_optional_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _validate_optional_email(value: Optional[str]) -> Optional[str]:
    cleaned = _clean_optional_str(value)
    if cleaned is None:
        return None
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned.lower()


def _validate_optional_url(value: Optional[str]) -> Optional[str]:
    cleaned = _clean_optional_str(value)
    if cleaned is None:
        return None
    return validate_safe_url(cleaned)


def validate_password_strength(value: str, strict: bool = False) -> str:
    """Validate password bytes and optional complexity rules."""
    if not value or not value.strip():
        raise ValueError("Password cannot be empty or whitespace.")
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes.")
    if strict:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must include at least one letter and one number.")
    return value


# ---------------------------------------------------------------------------
# Authentication & User Management (keeps v1 UserCreate/UserResponse intact)
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    """Legacy-compatible payload for /register and /login."""

    username: str = Field(..., min_length=1, max_length=100, examples=["alex_dev"])
    password: str = Field(..., min_length=1, max_length=72, examples=["strongpass123"])
    email: Optional[str] = Field(default=None, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=150)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return _strip_non_empty(value, "username")

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value, strict=False)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_email(value)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_str(value)


class WebRegisterRequest(BaseModel):
    """Stricter registration payload for web UI accounts."""

    username: str = Field(..., min_length=3, max_length=60)
    email: str = Field(..., max_length=255)
    full_name: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = _strip_non_empty(value, "username").lower()
        if not re.match(r"^[a-z0-9_.-]+$", cleaned):
            raise ValueError("Username may only contain letters, numbers, dots, underscores, and hyphens.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        res = _validate_optional_email(value)
        if not res:
            raise ValueError("Email address is required.")
        return res

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return _strip_non_empty(value, "full_name")

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value, strict=True)


class WebLoginRequest(BaseModel):
    """Login via username or email."""

    identifier: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("identifier")
    @classmethod
    def validate_identifier(cls, value: str) -> str:
        return _strip_non_empty(value, "username or email")


class PasswordChangeRequest(BaseModel):
    """Payload for changing the current user's password."""

    current_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_password_strength(value, strict=True)


class AccountUpdateRequest(BaseModel):
    """Update basic user account fields."""

    full_name: Optional[str] = Field(default=None, max_length=150)
    email: Optional[str] = Field(default=None, max_length=255)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_str(value)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_email(value)


class DeleteAccountRequest(BaseModel):
    """Requires password confirmation before permanently deleting account."""

    password: str = Field(..., min_length=1, max_length=72)
    confirm_text: str = Field(..., min_length=1, max_length=20)


class UserResponse(BaseModel):
    """Public user representation (never exposes password hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    created_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    """JWT access token response returned on login."""

    access_token: str
    token_type: str = "bearer"


# ---------------------------------------------------------------------------
# Applications & Status History (backward compatible with v1 tests)
# ---------------------------------------------------------------------------


class ApplicationCreate(BaseModel):
    """Payload for creating a job application."""

    company: str = Field(..., min_length=1, max_length=150, examples=["TechCorp"])
    role: str = Field(..., min_length=1, max_length=150, examples=["Backend Engineer"])
    status: ApplicationStatus = Field(default=ApplicationStatus.APPLIED)
    applied_date: date = Field(default_factory=date.today)
    job_link: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None)

    job_description: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=150)
    work_mode: Optional[str] = Field(default=None, max_length=30)
    employment_type: Optional[str] = Field(default=None, max_length=50)
    experience_req: Optional[str] = Field(default=None, max_length=100)
    salary_range: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    category: Optional[str] = Field(default=None, max_length=100)
    recruiter_name: Optional[str] = Field(default=None, max_length=120)
    recruiter_email: Optional[str] = Field(default=None, max_length=255)
    contact_info: Optional[str] = Field(default=None, max_length=255)
    next_follow_up_date: Optional[date] = None
    deadline_date: Optional[date] = None
    interview_date: Optional[datetime] = None
    resume_version: Optional[str] = Field(default=None, max_length=120)

    @field_validator("company")
    @classmethod
    def validate_company(cls, value: str) -> str:
        return _strip_non_empty(value, "company")

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        return _strip_non_empty(value, "role")

    @field_validator("job_link")
    @classmethod
    def check_job_link(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)

    @field_validator("recruiter_email")
    @classmethod
    def check_recruiter_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_email(value)


class ApplicationUpdate(BaseModel):
    """Payload for updating any subset of fields on an existing application."""

    company: Optional[str] = Field(default=None, min_length=1, max_length=150)
    role: Optional[str] = Field(default=None, min_length=1, max_length=150)
    status: Optional[ApplicationStatus] = None
    applied_date: Optional[date] = None
    job_link: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = None
    status_change_note: Optional[str] = Field(default=None, max_length=500)

    job_description: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=150)
    work_mode: Optional[str] = Field(default=None, max_length=30)
    employment_type: Optional[str] = Field(default=None, max_length=50)
    experience_req: Optional[str] = Field(default=None, max_length=100)
    salary_range: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    category: Optional[str] = Field(default=None, max_length=100)
    recruiter_name: Optional[str] = Field(default=None, max_length=120)
    recruiter_email: Optional[str] = Field(default=None, max_length=255)
    contact_info: Optional[str] = Field(default=None, max_length=255)
    next_follow_up_date: Optional[date] = None
    deadline_date: Optional[date] = None
    interview_date: Optional[datetime] = None
    resume_version: Optional[str] = Field(default=None, max_length=120)

    @field_validator("company")
    @classmethod
    def validate_company(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_non_empty(value, "company")

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_non_empty(value, "role")

    @field_validator("job_link")
    @classmethod
    def check_job_link(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)

    @field_validator("recruiter_email")
    @classmethod
    def check_recruiter_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_email(value)


class StatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    previous_status: Optional[str]
    new_status: str
    notes: Optional[str]
    changed_at: datetime


class ApplicationResponse(BaseModel):
    """Serialized job application returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    company_id: Optional[int] = None
    company: str
    role: str
    status: ApplicationStatus
    applied_date: date
    job_link: Optional[str]
    notes: Optional[str]

    job_description: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    employment_type: Optional[str] = None
    experience_req: Optional[str] = None
    salary_range: Optional[str] = None
    source: Optional[str] = None
    category: Optional[str] = None
    recruiter_name: Optional[str] = None
    recruiter_email: Optional[str] = None
    contact_info: Optional[str] = None
    next_follow_up_date: Optional[date] = None
    deadline_date: Optional[date] = None
    interview_date: Optional[datetime] = None
    resume_version: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class StatsResponse(BaseModel):
    """Legacy-compatible summary counts of a user's applications across core statuses."""

    total: int
    applied: int
    interview: int
    offer: int
    rejected: int


# ---------------------------------------------------------------------------
# Companies, Interviews, Reminders, Notes
# ---------------------------------------------------------------------------


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    website: Optional[str] = Field(default=None, max_length=500)
    industry: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=150)
    size: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _strip_non_empty(value, "company name")

    @field_validator("website")
    @classmethod
    def check_website(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)


class CompanyUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    website: Optional[str] = Field(default=None, max_length=500)
    industry: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=150)
    size: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _strip_non_empty(value, "company name")

    @field_validator("website")
    @classmethod
    def check_website(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)


class InterviewCreate(BaseModel):
    application_id: int
    round_name: str = Field(default="Technical Round", min_length=1, max_length=120)
    interview_at: Optional[datetime] = None
    mode: Optional[str] = Field(default="Video Call", max_length=60)
    company_research: Optional[str] = None
    tech_questions: Optional[str] = None
    hr_questions: Optional[str] = None
    topics_to_revise: Optional[str] = None
    questions_to_ask: Optional[str] = None
    post_feedback: Optional[str] = None
    status: str = Field(default="scheduled", max_length=30)


class InterviewUpdate(BaseModel):
    round_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    interview_at: Optional[datetime] = None
    mode: Optional[str] = Field(default=None, max_length=60)
    company_research: Optional[str] = None
    tech_questions: Optional[str] = None
    hr_questions: Optional[str] = None
    topics_to_revise: Optional[str] = None
    questions_to_ask: Optional[str] = None
    post_feedback: Optional[str] = None
    status: Optional[str] = Field(default=None, max_length=30)


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    reminder_type: str = Field(default="follow_up", max_length=30)
    due_at: datetime
    application_id: Optional[int] = None
    notes: Optional[str] = None

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str) -> str:
        return _strip_non_empty(value, "title")

    @field_validator("reminder_type")
    @classmethod
    def check_type(cls, value: str) -> str:
        allowed = {"interview", "follow_up", "deadline", "study"}
        cleaned = value.strip().lower()
        if cleaned not in allowed:
            raise ValueError(f"reminder_type must be one of: {', '.join(sorted(allowed))}")
        return cleaned


class ReminderUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    reminder_type: Optional[str] = Field(default=None, max_length=30)
    due_at: Optional[datetime] = None
    is_completed: Optional[bool] = None
    notes: Optional[str] = None


class NoteCreate(BaseModel):
    application_id: Optional[int] = None
    title: Optional[str] = Field(default=None, max_length=150)
    content: str = Field(..., min_length=1, max_length=5000)

    @field_validator("content")
    @classmethod
    def check_content(cls, value: str) -> str:
        return _strip_non_empty(value, "content")


class QuestionCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=80)
    difficulty: str = Field(default="Beginner", max_length=30)
    question: str = Field(..., min_length=5, max_length=1000)
    answer: str = Field(..., min_length=2, max_length=4000)
    example: Optional[str] = Field(default=None, max_length=2000)


class QuestionProgressUpdate(BaseModel):
    is_practiced: Optional[bool] = None
    user_notes: Optional[str] = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------------
# Profile Intelligence, Skills & Learning Tasks
# ---------------------------------------------------------------------------


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=150)
    headline: Optional[str] = Field(default=None, max_length=200)
    bio: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)
    github_url: Optional[str] = Field(default=None, max_length=500)
    linkedin_url: Optional[str] = Field(default=None, max_length=500)
    portfolio_url: Optional[str] = Field(default=None, max_length=500)
    resume_text: Optional[str] = None
    education: Optional[list[dict[str, Any]]] = None
    experience: Optional[list[dict[str, Any]]] = None
    projects: Optional[list[dict[str, Any]]] = None
    certifications: Optional[list[dict[str, Any]]] = None
    career_preferences: Optional[list[str]] = None

    @field_validator("github_url", "linkedin_url", "portfolio_url")
    @classmethod
    def check_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)


class UserSkillUpsert(BaseModel):
    skill_name: str = Field(..., min_length=1, max_length=100)
    category: str = Field(default="Technical", max_length=80)
    self_level: int = Field(default=2, ge=1, le=5)
    target_level: int = Field(default=4, ge=1, le=5)
    user_confirmed: bool = True
    evidence_projects: Optional[str] = Field(default=None, max_length=500)
    needs_verification: bool = False


class LearningTaskCreate(BaseModel):
    skill_name: str = Field(..., min_length=1, max_length=120)
    current_level: str = Field(default="Beginner", max_length=40)
    target_level: str = Field(default="Intermediate", max_length=40)
    priority: str = Field(default="Medium", max_length=20)
    resource_url: Optional[str] = Field(default=None, max_length=500)
    practice_task: Optional[str] = Field(default=None, max_length=2000)
    status: str = Field(default="todo", max_length=20)
    due_date: Optional[date] = None

    @field_validator("resource_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)


class LearningTaskUpdate(BaseModel):
    skill_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    current_level: Optional[str] = Field(default=None, max_length=40)
    target_level: Optional[str] = Field(default=None, max_length=40)
    priority: Optional[str] = Field(default=None, max_length=20)
    resource_url: Optional[str] = Field(default=None, max_length=500)
    practice_task: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[str] = Field(default=None, max_length=20)
    due_date: Optional[date] = None

    @field_validator("resource_url")
    @classmethod
    def check_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_optional_url(value)
