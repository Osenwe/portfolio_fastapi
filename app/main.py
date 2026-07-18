from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import auth, contact, messages, users
from app.security import CSRF_HEADER_NAME

settings = get_settings()

app = FastAPI(
    title="benyeogorosenwe.com API",
    description="Contact form + private admin dashboard API.",
    # Keep interactive docs off in production - this API is unauthenticated
    # for the contact endpoint and holds real visitor data behind the rest.
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", CSRF_HEADER_NAME],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Reshapes FastAPI's default 422 body into {success, errors} so it's
    consistent across the API and matches what Contact.jsx already expects
    from the old Django backend (`data.errors ? Object.values(data.errors)...`)."""
    errors: dict[str, list[str]] = {}
    for error in exc.errors():
        field = str(error["loc"][-1]) if error.get("loc") else "non_field_errors"
        errors.setdefault(field, []).append(error["msg"])
    return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"success": False, "errors": errors})


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(contact.router)
app.include_router(messages.router)


@app.get("/")
async def health_check():
    return {"status": "ok", "service": "benyeogorosenwe-api"}
