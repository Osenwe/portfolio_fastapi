"""User management - only an is_owner user can list/create/delete other
users, per the "only me can add or remove users" requirement. Any
authenticated user can change their own password (see routers/auth.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_owner, require_owner_csrf_protected
from app.models import User
from app.schemas import UserCreateIn, UserOut
from app.security import hash_password
from app.serializers import serialize_user

router = APIRouter(prefix="/api/admin/users", tags=["users"])


@router.get("", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db), _owner: User = Depends(require_owner)):
    result = await db.execute(select(User).order_by(User.created_at))
    return [serialize_user(u) for u in result.scalars().all()]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateIn,
    db: AsyncSession = Depends(get_db),
    _owner: User = Depends(require_owner_csrf_protected),
):
    email = payload.email.lower().strip()
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    user = User(email=email, hashed_password=hash_password(payload.password), is_owner=payload.is_owner)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return serialize_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    owner: User = Depends(require_owner_csrf_protected),
):
    if user_id == owner.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You can't delete your own account")

    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.is_owner:
        owner_count = await db.scalar(select(func.count()).select_from(User).where(User.is_owner.is_(True)))
        if owner_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Can't delete the last remaining owner account",
            )

    await db.delete(target)
    await db.commit()
