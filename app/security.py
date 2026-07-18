"""
Password hashing, JWT issuance/verification, and CSRF token helpers.

Auth model: short-lived JWT access token + longer-lived JWT refresh token,
both delivered as httpOnly cookies (immune to XSS reading them). Because the
frontend and this API live on different origins, the cookies must be
SameSite=None; Secure in production, which by itself does NOT protect
against CSRF - so every state-changing request also requires a matching
`X-CSRF-Token` header against a non-httpOnly `csrf_token` cookie (the
"double-submit cookie" pattern). See app/deps.py for where this is enforced.
"""
from __future__ import annotations

import datetime as dt
import secrets

import jwt
from passlib.context import CryptContext
from starlette.responses import Response

from app.config import get_settings
from app.models import User

settings = get_settings()

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def _create_token(user: User, token_type: str, expires_delta: dt.timedelta) -> str:
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "is_owner": user.is_owner,
        "token_version": user.token_version,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user: User) -> str:
    return _create_token(user, "access", dt.timedelta(minutes=settings.access_token_expire_minutes))


def create_refresh_token(user: User) -> str:
    return _create_token(user, "refresh", dt.timedelta(days=settings.refresh_token_expire_days))


def decode_token(token: str) -> dict:
    """Raises jwt.PyJWTError (ExpiredSignatureError, InvalidTokenError, ...) on failure."""
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _cookie_kwargs() -> dict:
    """Shared cookie flags. SameSite=None is required for a cross-origin
    frontend to send the cookie at all, which in turn requires Secure - so
    in local (non-HTTPS) dev we fall back to Lax, which browsers still send
    for same-site requests (localhost:3000 <-> localhost:8000 counts as
    same-site) without requiring HTTPS."""
    if settings.is_production:
        return {"secure": True, "samesite": "none"}
    return {"secure": False, "samesite": "lax"}


def set_auth_cookies(response: Response, user: User) -> None:
    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)
    csrf_token = generate_csrf_token()
    cookie_kwargs = _cookie_kwargs()

    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        path="/",
        **cookie_kwargs,
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        path="/api/admin/auth",
        **cookie_kwargs,
    )
    # NOT httpOnly - the frontend JS needs to read this and echo it back in
    # the X-CSRF-Token header on mutating requests.
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_token,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=False,
        path="/",
        **cookie_kwargs,
    )


def set_access_cookie_only(response: Response, user: User) -> None:
    """Used by the refresh endpoint - rotates just the access token."""
    cookie_kwargs = _cookie_kwargs()
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        create_access_token(user),
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        path="/",
        **cookie_kwargs,
    )


def clear_auth_cookies(response: Response) -> None:
    cookie_kwargs = _cookie_kwargs()
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/", **cookie_kwargs)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/admin/auth", **cookie_kwargs)
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", **cookie_kwargs)
