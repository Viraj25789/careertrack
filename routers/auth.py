"""Authentication & user account API endpoints (legacy JWT + cookie web auth)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import (
    clear_auth_cookies,
    create_access_token,
    get_current_user,
    hash_password,
    set_auth_cookies,
    verify_password,
)
from database import get_db
from models import User
from schemas import (
    AccountUpdateRequest,
    DeleteAccountRequest,
    PasswordChangeRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    WebLoginRequest,
    WebRegisterRequest,
)
from security import enforce_auth_rate_limit
from services.activity_service import log_activity
from services.seed_service import ensure_user_profile

router = APIRouter(tags=["Authentication"])


# ---------------------------------------------------------------------------
# Legacy v1 JSON JWT Endpoints (preserved for full backward compatibility)
# ---------------------------------------------------------------------------


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Create a new user with a bcrypt-hashed password."""
    enforce_auth_rate_limit(request, scope="register")
    existing_user = db.query(User).filter(User.username == payload.username).first()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )
    if payload.email:
        existing_email = db.query(User).filter(User.email == payload.email.lower()).first()
        if existing_email is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email address is already registered",
            )

    user = User(
        username=payload.username,
        email=payload.email.lower() if payload.email else None,
        full_name=payload.full_name,
        password=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email is already registered",
        )
    db.refresh(user)
    ensure_user_profile(db, user)
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and receive a JWT access token",
)
def login(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Verify username and password, returning a signed JWT on success."""
    enforce_auth_rate_limit(request, scope="login")
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not verify_password(payload.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user_id=user.id, username=user.username)
    return TokenResponse(access_token=token)


# ---------------------------------------------------------------------------
# Cookie + CSRF Web Session Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/api/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new web account and sign in",
)
def web_register(
    payload: WebRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    enforce_auth_rate_limit(request, scope="web_register")
    existing = (
        db.query(User)
        .filter(or_(User.username == payload.username, User.email == payload.email))
        .first()
    )
    if existing is not None:
        if existing.email == payload.email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with that email address already exists.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered.",
        )
    db.refresh(user)
    ensure_user_profile(db, user)
    log_activity(db, user.id, "registered", "account", "Created CareerTrack account.", user.id)
    db.commit()

    token = create_access_token(user_id=user.id, username=user.username)
    set_auth_cookies(response, token)
    return user


@router.post(
    "/api/auth/login",
    response_model=UserResponse,
    summary="Sign in using username or email (sets HTTP-only session cookie)",
)
def web_login(
    payload: WebLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    enforce_auth_rate_limit(request, scope="web_login")
    ident = payload.identifier.strip().lower()
    user = (
        db.query(User)
        .filter(or_(User.username == payload.identifier.strip(), User.username == ident, User.email == ident))
        .first()
    )
    if user is None or not user.is_active or not verify_password(payload.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    token = create_access_token(user_id=user.id, username=user.username)
    set_auth_cookies(response, token)
    return user


@router.post("/api/auth/logout", summary="Clear authentication session cookies")
def web_logout(response: Response) -> dict[str, str]:
    clear_auth_cookies(response)
    return {"message": "Signed out successfully."}


@router.get("/api/auth/me", response_model=UserResponse, summary="Get current user info")
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.put("/api/auth/account", response_model=UserResponse, summary="Update user name or email")
def update_account(
    payload: AccountUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    if payload.email and payload.email != current_user.email:
        conflict = db.query(User).filter(User.email == payload.email, User.id != current_user.id).first()
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="That email address is already linked to another account.",
            )
        current_user.email = payload.email
    if payload.full_name is not None:
        current_user.full_name = payload.full_name

    log_activity(db, current_user.id, "updated_account", "account", "Updated account details.", current_user.id)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/api/auth/change-password", summary="Change authenticated user's password")
def change_password(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    if not verify_password(payload.current_password, current_user.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    current_user.password = hash_password(payload.new_password)
    log_activity(db, current_user.id, "password_changed", "account", "Changed account password.", current_user.id)
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/api/auth/delete-account", summary="Permanently delete account and all private data")
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    if payload.confirm_text.strip().upper() != "DELETE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please type DELETE to confirm permanent account removal.",
        )
    if not verify_password(payload.password, current_user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password confirmation failed.",
        )

    db.delete(current_user)
    db.commit()
    clear_auth_cookies(response)
    return {"message": "Account and all associated data have been permanently deleted."}
