"""
Creates (or updates) the single owner admin account from ADMIN_EMAIL /
ADMIN_PASSWORD in your .env. Safe to re-run - it upserts by email.

Usage (from the backend_fastapi/ directory, with your .env in place):
    python -m scripts.seed_admin

After this runs successfully, log in once, use "Change Password" in
Settings to set a password only you know, and consider removing
ADMIN_PASSWORD from .env (ADMIN_EMAIL can stay - it's not a secret).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import AsyncSessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402

settings = get_settings()


async def main() -> None:
    if not settings.admin_email or not settings.admin_password:
        print("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env before running this script.")
        return

    email = settings.admin_email.lower().strip()

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

        if user:
            user.hashed_password = hash_password(settings.admin_password)
            user.is_owner = True
            user.is_active = True
            user.failed_login_attempts = 0
            user.locked_until = None
            user.token_version += 1  # invalidate any existing sessions
            print(f"Updated existing user: {email}")
        else:
            user = User(
                email=email,
                hashed_password=hash_password(settings.admin_password),
                is_owner=True,
                is_active=True,
            )
            db.add(user)
            print(f"Created owner user: {email}")

        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
