# Recruiter.AI — Backend

FastAPI modular monolith (see the technical blueprint). Phase 0: foundation.

## Layout

```
app/
├── main.py              FastAPI app, CORS, lifespan
├── api/router.py        registers all route modules
├── api/routes/          controllers (thin: validate -> call service)
├── core/config.py       settings from backend/.env
├── core/logging.py      JSON logging
└── db/session.py        SQLAlchemy engine, get_db dependency, Base
tests/                   pytest
```

Later phases add `models/`, `schemas/`, `repositories/`, `services/`, `ai/`, `workers/`.

## Setup (Windows / PowerShell)

```powershell
cd backend
python -m venv venv                       # only if venv doesn't exist
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env               # then fill in real values
```

## Run

```powershell
uvicorn app.main:app --reload
```

- http://127.0.0.1:8000/health     -> process is up
- http://127.0.0.1:8000/health/db  -> database reachable
- http://127.0.0.1:8000/docs       -> Swagger UI

## Test

```powershell
pytest
```

## Database migrations

The schema is owned by **Supabase CLI** migrations in `../supabase/migrations`, not by
SQLAlchemy/Alembic. From the repository root:

```powershell
npm run db:new -- <name>      # create a migration file
npm run db:push:dry           # preview against remote
npm run db:push               # apply to remote
npm run db:list               # compare local vs remote
```

SQLAlchemy models must mirror the migrated tables. Never call `Base.metadata.create_all()`.

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Session pooler URI with `postgresql+psycopg://` prefix |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_JWKS_URL` | Public keys used to verify Supabase Auth JWTs |
| `APP_ENV` | local / development / staging / production / test |
| `LOG_LEVEL` | DEBUG / INFO / WARNING / ERROR |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins |

## Phase 3: candidates and resumes

- Needs `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env` (server-side only, never in the frontend).
- `pip install -r requirements.txt` adds `pypdf`, `python-docx` and `python-multipart`.
- Endpoints: `/candidates` (CRUD) and `/candidates/{id}/resumes` (upload, detail, `/download` signed URL).
- No new migration: the `candidates` and `resumes` tables and the private `resumes` bucket already exist.
