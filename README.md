# Recruiter.AI

AI-assisted applicant tracking system (ATS) for a single organization's HR team.

| Layer | Tech |
|---|---|
| Frontend | React + Vite (`frontend/`) |
| Backend | FastAPI, SQLAlchemy, psycopg (`backend/`) |
| Database / Auth / Storage | Supabase (Postgres, Auth, private Storage) |
| Migrations | Supabase CLI (`supabase/migrations/`) |

## Prerequisites

- Node.js 20+ and npm
- Python 3.11+
- A Supabase project

## 1. Clone and install

```powershell
git clone <repo-url>; cd Recruiter.AI
npm install                    # root: Supabase CLI
cd frontend; npm install; cd ..
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

## 2. Configure environment

```powershell
Copy-Item backend\.env.example backend\.env
```

Fill in `backend/.env` (see [backend/README.md](backend/README.md) for each variable):

- `DATABASE_URL` – Supabase Dashboard → Connect → Session pooler (keep the `postgresql+psycopg://` prefix).
- `SUPABASE_URL` and `SUPABASE_JWKS_URL` – from your project ref.

`backend/.env` is git-ignored. **Never commit secrets.**

## 3. Apply database migrations

```powershell
npx supabase login
npx supabase link --project-ref <project-ref>
npm run db:push:dry            # preview
npm run db:push                # apply
npm run db:list                # local and remote should match
```

Migrations create the core tables, enable RLS with policies, and create the private `resumes` Storage bucket.

## 4. Create a test HR user

Supabase Dashboard → Authentication → Users → Add user → Create new user (tick *Auto Confirm User*).
A matching row in `public.users` is created automatically by a database trigger.

## 5. Run

```powershell
# backend (http://127.0.0.1:8000, docs at /docs)
cd backend; .\venv\Scripts\Activate.ps1; uvicorn app.main:app --reload

# frontend (http://localhost:5173)
cd frontend; npm run dev
```

## 6. Test

```powershell
cd backend; .\venv\Scripts\Activate.ps1; pytest
```

## Project layout

```
backend/    FastAPI app and tests
frontend/   React + Vite app
supabase/   Supabase CLI config and SQL migrations
```

## Auth (Phase 1)

- Backend verifies Supabase JWTs via JWKS (`app/core/security.py`); `GET /me` returns the caller.
- Frontend: copy `frontend/.env.example` to `frontend/.env` and fill in the Supabase URL + anon key; log in at `/login`.

