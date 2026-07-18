"""FastAPI dependencies for authentication and CSRF protection."""
from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.security import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, CSRF_HEADER_NAME, decode_token

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
)


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        raise CREDENTIALS_ERROR

    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise CREDENTIALS_ERROR

    if payload.get("type") != "access":
        raise CREDENTIALS_ERROR

    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise CREDENTIALS_ERROR

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise CREDENTIALS_ERROR

    # If the token was issued before a password change / token revocation,
    # token_version will have moved on - reject it even though it's not
    # technically expired yet.
    if payload.get("token_version") != user.token_version:
        raise CREDENTIALS_ERROR

    return user


async def require_owner(user: User = Depends(get_current_user)) -> User:
    if not user.is_owner:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner access required")
    return user


def verify_csrf(request: Request) -> None:
    """Double-submit CSRF check for state-changing requests. The cookie is
    readable by frontend JS (not httpOnly) specifically so it can be echoed
    back in this header; an attacker forging a cross-site request can't read
    the victim's cookie value to put in the header themselves."""
    cookie_value = request.cookies.get(CSRF_COOKIE_NAME)
    header_value = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_value or not header_value or cookie_value != header_value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid")


async def get_current_user_csrf_protected(
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(get_current_user),
) -> User:
    """Use this (instead of get_current_user) on every POST/PATCH/DELETE route."""
    return user


async def require_owner_csrf_protected(
    _csrf: None = Depends(verify_csrf),
    user: User = Depends(require_owner),
) -> User:
    return user
