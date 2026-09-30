from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AdminAccessLog, User

router = APIRouter(prefix="/api/auth", tags=["auth"])
password_hasher = PasswordHasher()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: int
    username: str


def _record_access(
    db: Session,
    request: Request,
    event: str,
    username: str,
    user_id: int | None = None,
) -> None:
    db.add(
        AdminAccessLog(
            user_id=user_id,
            username_attempted=username,
            event=event,
            ip_address=request.client.host if request.client else None,
        )
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticazione richiesta.",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessione non valida.",
        )
    return user


def require_api_auth(request: Request, db: Session = Depends(get_db)) -> None:
    path = request.url.path
    if (
        not path.startswith("/api/")
        or path == "/api/health"
        or path == "/api/auth/login"
        or path.startswith("/api/public/")
    ):
        return
    get_current_user(request, db)


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> User:
    user = db.scalar(select(User).where(User.username == payload.username))
    authenticated = False
    if user is not None:
        try:
            authenticated = password_hasher.verify(user.password_hash, payload.password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            authenticated = False

    if user is None or not authenticated or not user.is_active:
        _record_access(db, request, "login_fail", payload.username)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nome utente o password non validi.",
        )

    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = password_hasher.hash(payload.password)
    user.last_login_at = datetime.now(UTC)
    _record_access(db, request, "login_ok", payload.username, user.id)
    db.commit()
    request.session.clear()
    request.session["user_id"] = user.id
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    _record_access(db, request, "logout", user.username, user.id)
    db.commit()
    request.session.clear()


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> User:
    return user
