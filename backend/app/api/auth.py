import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import AuditLog, User
from backend.app.security import create_access_token, get_current_user, verify_password


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

MAX_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60
_failures: dict[str, deque] = defaultdict(deque)


def _recent_failures(key: str, now: float) -> deque:
    window = _failures[key]
    while window and now - window[0] > LOCKOUT_SECONDS:
        window.popleft()
    return window


def reset_throttle() -> None:
    """Clear all counters (used by tests)."""
    _failures.clear()


def _audit(db: Session, action: str, email: str, user: User | None, request: Request) -> None:
    db.add(AuditLog(
        actor_id=user.id if user else None,
        action=action, entity_type="auth", entity_id=email[:100],
        details=json.dumps({"ip": request.client.host if request.client else None}),
    ))
    db.commit()


@router.post("/token")
def login(
    request: Request,
    credentials: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """OAuth2 password flow with lockout: 5 failures in 15 minutes locks the account
    for the rest of the window. Failures, lockouts and successes are audited."""
    email = credentials.username.lower()
    now = time.monotonic()
    window = _recent_failures(email, now)
    if len(window) >= MAX_FAILURES:
        retry = int(LOCKOUT_SECONDS - (now - window[0])) + 1
        _audit(db, "login_locked", email, None, request)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {retry // 60 + 1} minutes.",
            headers={"Retry-After": str(retry)},
        )
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(
        credentials.password, user.password_hash
    ):
        window.append(now)
        _audit(db, "login_failed", email, user, request)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    _failures.pop(email, None)
    _audit(db, "login_succeeded", email, user, request)
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "expires_in": 3600,
    }


@router.get("/me")
def who_am_i(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}
