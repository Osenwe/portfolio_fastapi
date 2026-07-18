from __future__ import annotations

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth_service import LoginError, LoginFailureReason, authenticate_user, change_password
from app.database import get_db
from app.deps import get_current_user, get_current_user_csrf_protected
from app.models import User
from app.schemas import ChangePasswordIn, LoginIn, MeOut
from app.security import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    decode_token,
    set_access_cookie_only,
    set_auth_cookies,
    verify_password,
)
from app.serializers import serialize_user

router = APIRouter(prefix="/api/admin/auth", tags=["auth"])


@router.post("/login", response_model=MeOut)
async def login(payload: LoginIn, response: Response, db: AsyncSession = Depends(get_db)):
    try:
        user = await authenticate_user(db, payload.email, payload.password)
    except LoginError as exc:
        if exc.reason is LoginFailureReason.ACCOUNT_LOCKED:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Too many failed attempts. Try again in {exc.retry_after_minutes} minute(s).",
            )
        # Deliberately identical message for "no such account" and "wrong
        # password" so the response can't be used to enumerate accounts.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    set_auth_cookies(response, user)
    return serialize_user(user)


@router.post("/logout")
async def logout(response: Response):
    clear_auth_cookies(response)
    return {"success": True}


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(get_current_user)):
    return serialize_user(user)


@router.post("/refresh", response_model=MeOut)
async def refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired, please log in again")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user = await db.get(User, int(payload["sub"]))
    if user is None or not user.is_active or payload.get("token_version") != user.token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired, please log in again")

    set_access_cookie_only(response, user)
    return serialize_user(user)


@router.post("/change-password")
async def change_password_route(
    payload: ChangePasswordIn,
    response: Response,
    user: User = Depends(get_current_user_csrf_protected),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    await change_password(db, user, payload.new_password)
    # token_version just changed, so re-issue cookies now or the access
    # token already in the browser would fail on the very next request.
    set_auth_cookies(response, user)
    return {"success": True}
