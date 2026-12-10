# Outfit AI

**Live demo: https://outfit-ai-topaz.vercel.app** — click *View demo* (no sign-up needed).

Photograph your clothes, get outfit suggestions that suit the occasion, and save the ones you
like into libraries. Suggestions come from a local color-theory engine — no external AI service
or dataset.

## Features

- **Wardrobe** — upload photos (several at once, drag and drop, or a `.zip`). Main colors are
  read from the pixels; you pick each item's category and can adjust color, pattern and notes.
- **Suggestions** — occasion-aware (casual, work, formal, evening), can be built around a chosen
  garment, shuffled, and tells you what your wardrobe is missing.
- **Library** — save outfits into named collections and move them between collections.
- **Color book** — the color-wheel schemes behind the scoring, plus a combination checker.
- **Accounts** — private per user; change password or permanently delete everything.
- **Demo** — one click, read-only sample account.

## Stack

FastAPI, SQLAlchemy, Alembic and PostgreSQL; React, TypeScript and Vite. Photos are stored in
the database (resized, with thumbnails) and served only to their owner.

## Run locally

Needs Python 3.12, Node 22+ and a local Postgres.

```bash
psql postgres -c "CREATE ROLE outfit LOGIN PASSWORD 'outfit'"
```
```bash
psql postgres -c "CREATE DATABASE outfit_ai OWNER outfit"
```

Backend:

```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt -r requirements-dev.txt
```
```bash
cd backend && source .venv/bin/activate && alembic upgrade head && python seed_demo.py && uvicorn app.main:app --reload --port 8000
```

Frontend (second terminal):

```bash
cd frontend && npm install && npm run dev
```

App: http://localhost:5173. API docs (development only): http://localhost:8000/docs.

## Tests

```bash
cd backend && source .venv/bin/activate && pytest
```
```bash
cd frontend && npm test && npm run lint && npm run build
```

CI runs both, and applies the migrations to a real Postgres.

## Deploy (Vercel + Neon)

`vercel.json` serves the frontend and the API (`api/index.py`) from one origin.

1. Create a Postgres database (e.g. Neon) and copy its **pooled** connection string.
2. Apply the schema and demo data from your machine:
   ```bash
   cd backend && source .venv/bin/activate && DATABASE_URL='<connection string>' sh -c 'alembic upgrade head && python seed_demo.py'
   ```
3. Set these in the Vercel project (Production):

   | Variable | Value |
   |---|---|
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | the connection string |
   | `JWT_SECRET` | `openssl rand -hex 32` |
   | `TRUST_PROXY_HEADERS` | `true` |
   | `MAX_UPLOAD_MB` | `4` |
   | `VITE_MAX_UPLOAD_MB` | `4` |

4. `vercel deploy --prod`

Run step 2 again after any new migration. All settings are listed in `backend/.env.example`.

## Security notes

Passwords are bcrypt-hashed; failed logins are rate-limited per email and IP; uploads are
validated by content with size, pixel-count and zip-bomb limits; every record is scoped to its
owner; production start-up fails without a strong `JWT_SECRET`.

## Known limitations

- No "forgot password" or email verification (needs an email provider).
- Garment category is chosen by hand; color detection works best on a plain background.
- HEIC photos aren't supported; export as JPEG.
- The login token is kept in `localStorage` and can't be revoked before it expires (7 days).
- On Vercel, uploads are limited to 4MB per request (photos are shrunk in the browser; large
  zips need splitting).
- Photos in Postgres suit a small user base; move to object storage if it grows.
