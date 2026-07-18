"""
Login business logic, kept separate from the router so the brute-force
protection rules are easy to find and reason about in one place.
"""
from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import User
from app.security import hash_password, verify_password

settings = get_settings()


class LoginFailureReason(enum.Enum):
    INVALID_CREDENTIALS = "invalid_credentials"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_INACTIVE = "account_inactive"


class LoginError(Exception):
    def __init__(self, reason: LoginFailureReason, retry_after_minutes: int | None = None):
        self.reason = reason
        self.retry_after_minutes = retry_after_minutes
        super().__init__(reason.value)


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    """Validates credentials and enforces DB-backed lockout. Always raises
    LoginError with a generic INVALID_CREDENTIALS reason when the email
    doesn't exist, so the API response can't be used to enumerate accounts."""
    result = await db.execute(select(User).where(User.email == email.lower().strip()))
    user = result.scalar_one_or_none()

    if user is None:
        raise LoginError(LoginFailureReason.INVALID_CREDENTIALS)

    now = dt.datetime.now(dt.timezone.utc)
    if user.locked_until and user.locked_until > now:
        remaining = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        raise LoginError(LoginFailureReason.ACCOUNT_LOCKED, retry_after_minutes=remaining)

    if not user.is_active:
        raise LoginError(LoginFailureReason.ACCOUNT_INACTIVE)

    if not verify_password(password, user.hashed_password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.login_max_attempts:
            user.locked_until = now + dt.timedelta(minutes=settings.login_lockout_minutes)
            user.failed_login_attempts = 0
        await db.commit()
        raise LoginError(LoginFailureReason.INVALID_CREDENTIALS)

    # Success - clear any lockout state and record the login.
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    await db.commit()
    await db.refresh(user)
    return user


async def change_password(db: AsyncSession, user: User, new_password: str) -> None:
    user.hashed_password = hash_password(new_password)
    # Bumping token_version invalidates every previously-issued access/refresh
    # token for this user, forcing re-login everywhere else they're signed in.
    user.token_version += 1
    await db.commit()
