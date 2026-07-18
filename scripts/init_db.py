"""
One-time (or run-again-when-the-schema-changes) table creation against the
real database. Not run automatically on every deploy/cold-start - see
app/database.py's NullPool comment for why keeping schema management out of
the request path matters on serverless.

Usage (from the backend_fastapi/ directory, with your .env in place):
    python -m scripts.init_db
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, engine  # noqa: E402
from app import models  # noqa: E402,F401  (import registers the models on Base.metadata)


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Tables created (or already existed).")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
