from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from models import ApplicationStatus


def _strip_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty or whitespace")
    return cleaned


class UserCreate(BaseModel):
    """Payload for registering a new user or logging in."""

    username: str = Field(..., min_length=1, max_length=100, examples=["alex_dev"])
    password: str = Field(..., min_length=1, max_length=72, examples=["strongpass123"])

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return _strip_non_empty(value, "username")

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("password cannot be empty or whitespace")
        if len(value.encode("utf-8")) > 72:
            raise ValueError("password must be at most 72 bytes")
        return value


class UserResponse(BaseModel):
    """Public user representation returned after registration."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class TokenResponse(BaseModel):
    """JWT access token response returned on login."""

    access_token: str
    token_type: str = "bearer"


class ApplicationCreate(BaseModel):
    """Payload for creating a job application."""

    company: str = Field(..., min_length=1, max_length=150, examples=["TechCorp"])
    role: str = Field(..., min_length=1, max_length=150, examples=["Backend Engineer"])
    status: ApplicationStatus = Field(default=ApplicationStatus.APPLIED)
    applied_date: date = Field(default_factory=date.today)
    job_link: Optional[str] = Field(
        default=None,
        max_length=500,
        examples=["https://careers.techcorp.com/jobs/123"],
    )
    notes: Optional[str] = Field(
        default=None,
        examples=["Referred by a former teammate; focus on FastAPI & SQL."],
    )

    @field_validator("company")
    @classmethod
    def validate_company(cls, value: str) -> str:
        return _strip_non_empty(value, "company")

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        return _strip_non_empty(value, "role")


class ApplicationUpdate(BaseModel):
    """Payload for updating any subset of fields on an existing application."""

    company: Optional[str] = Field(default=None, min_length=1, max_length=150)
    role: Optional[str] = Field(default=None, min_length=1, max_length=150)
    status: Optional[ApplicationStatus] = None
    applied_date: Optional[date] = None
    job_link: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = None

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


class ApplicationResponse(BaseModel):
    """Serialized job application returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    company: str
    role: str
    status: ApplicationStatus
    applied_date: date
    job_link: Optional[str]
    notes: Optional[str]


class StatsResponse(BaseModel):
    """Summary counts of a user's applications across all statuses."""

    total: int
    applied: int
    interview: int
    offer: int
    rejected: int
