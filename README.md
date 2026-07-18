# benyeogorosenwe.com API

FastAPI backend for the contact form and the private `/admin` dashboard on
the Next.js frontend. Deployed as a Vercel Python (serverless) function,
backed by a Postgres database on Render.

## Stack

- FastAPI + SQLAlchemy 2.0 (async, `asyncpg`)
- Postgres (Render)
- Auth: JWT access + refresh tokens in httpOnly cookies, double-submit CSRF
  token, argon2 password hashing, DB-backed login lockout
- Deployed on Vercel via `api/index.py` (ASGI) + `vercel.json` rewrites

## Local setup

```bash
cd backend_fastapi
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env   # then fill in real values (a working .env already exists in this checkout)

python -m scripts.init_db      # creates tables (safe to re-run)
python -m scripts.seed_admin   # creates/updates the owner account from ADMIN_EMAIL/ADMIN_PASSWORD in .env

uvicorn app.main:app --reload --port 8000
```

Visit `http://localhost:8000/docs` (only available when `ENVIRONMENT=development`).

## Security notes

- **Passwords**: hashed with argon2 (via `passlib`), never stored/logged in plaintext.
- **Sessions**: short-lived (30 min) JWT access token + 7-day refresh token,
  both httpOnly cookies. A `csrf_token` cookie (readable by JS on purpose)
  must be echoed back in an `X-CSRF-Token` header on every POST/PATCH/DELETE
  request - see `app/deps.py::verify_csrf`.
- **Brute force**: after `LOGIN_MAX_ATTEMPTS` failed logins, the account is
  locked for `LOGIN_LOCKOUT_MINUTES`. This is tracked on the `users` row in
  Postgres rather than in-memory/Redis, because Vercel's serverless
  functions don't share process memory between invocations - an in-memory
  rate limiter would silently do nothing there.
- **User management**: only a user with `is_owner=True` can list/create/
  delete other users (`/api/admin/users`). Any authenticated user can change
  their own password (`/api/admin/auth/change-password`), which also
  invalidates all of that user's existing sessions.
- **Secrets**: everything sensitive comes from environment variables
  (`app/config.py`). `.env` is gitignored; only `.env.example` (placeholders)
  is committed.

## What still needs auth added

Nothing - every `/api/admin/*` route already requires a valid session
(`get_current_user` / `require_owner`), and mutating routes additionally
require the CSRF header. Only `POST /api/contact/submit/` is intentionally
public (it's the public contact form).

## Email sending

Wired up via Gmail SMTP (`app/email_service.py`), sending as
`SMTP_USERNAME` for both the contact-form autoresponder and manual admin
replies - both paths call the same `send_email()` function. If
`SMTP_USERNAME`/`SMTP_PASSWORD` aren't set, it logs instead of sending
(nothing else breaks).

To enable it:
1. Turn on 2-Step Verification on the sending Google account (required for
   App Passwords): https://myaccount.google.com/security
2. Generate an App Password: https://myaccount.google.com/apppasswords
   (choose "Mail" / a custom name like "portfolio backend"). Copy the
   16-character password it gives you.
3. Set `SMTP_USERNAME` (the Gmail address) and `SMTP_PASSWORD` (the App
   Password, not your normal Google password) in `.env` locally and in
   Vercel's Project Settings > Environment Variables for production, then
   redeploy.

## API surface

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/contact/submit/` | public | matches the old Django contract exactly |
| POST | `/api/admin/auth/login` | public | sets cookies |
| POST | `/api/admin/auth/logout` | - | clears cookies |
| GET | `/api/admin/auth/me` | session | |
| POST | `/api/admin/auth/refresh` | refresh cookie | rotates access token |
| POST | `/api/admin/auth/change-password` | session + CSRF | |
| GET | `/api/admin/users` | owner | |
| POST | `/api/admin/users` | owner + CSRF | |
| DELETE | `/api/admin/users/{id}` | owner + CSRF | can't delete yourself or the last owner |
| GET | `/api/admin/messages` | session | |
| GET | `/api/admin/messages/stats` | session | |
| GET | `/api/admin/messages/{id}` | session | |
| PATCH | `/api/admin/messages/{id}/status` | session + CSRF | |
| PATCH | `/api/admin/messages/{id}/notes` | session + CSRF | |
| PATCH | `/api/admin/messages/bulk/status` | session + CSRF | |
| DELETE | `/api/admin/messages/{id}` | session + CSRF | |
| DELETE | `/api/admin/messages/bulk` | session + CSRF | |
| POST | `/api/admin/messages/{id}/reply` | session + CSRF | multipart, sends email (stubbed), marks replied |
| POST | `/api/admin/messages/{id}/draft` | session + CSRF | multipart, no email send |

## Deploying to Vercel

1. Push this folder to the `portfolio_fastapi` GitHub repo (already done if
   you're reading this from that repo).
2. In Vercel: New Project > import `portfolio_fastapi` > Root Directory =
   repo root (this folder).
3. Add every variable from `.env` under Project Settings > Environment
   Variables, with `ENVIRONMENT=production`. Do **not** carry `ADMIN_PASSWORD`
   into production env vars beyond the one-time seed run.
4. After the first deploy, run `scripts/seed_admin.py` **locally** with
   `DATABASE_URL` pointed at the same Render DB (it already is, since you
   only have one Postgres instance) - Vercel doesn't give you a shell to run
   one-off scripts in.
5. Update the frontend's `NEXT_PUBLIC_API_URL` (in
   `frontend_nextjs/.env.development` or Vercel's env vars for that project)
   to the deployed API URL, and add that URL to `CORS_ALLOWED_ORIGINS` here
   if it isn't already covered.
