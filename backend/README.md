# Lakshya AI backend

FastAPI + SQLAlchemy + Alembic. Four modules (student, academics, learning, planning) plus a pure-Python `planner/` package.
Passwords use argon2, sessions use JWT with a server-side revoke list.

## Run locally
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env          # set JWT_SECRET; keep AUTO_CREATE_TABLES=true for a quick start
uvicorn app.main:app --reload    # http://localhost:8000/docs
pytest                           # about 150 tests, no network, SQLite
```
Frontend: `VITE_API_URL=http://localhost:8000` (already the default in `frontend/.env.example`).

## Production (Neon + Render)
1. `DATABASE_URL` = Neon **pooled** string. `MIGRATION_DATABASE_URL` = Neon **direct** string.
2. `APP_ENV=prod`, `JWT_SECRET` (32+ chars), `CORS_ORIGINS` = your Vercel URL, `TRUST_PROXY=true`.
3. `alembic upgrade heads` (each module has its own migration branch, so there are several heads), then create the first admin: `ADMIN_PASSWORD=... python -m scripts.seed_admin --email you@college.edu --name "Your Name"`.
4. Load the reviewed data: `python -m scripts.import_csv --dry-run`, then without `--dry-run` (or use the admin import page).
5. Set `JOB_SECRET` here and as a GitHub secret (with `BACKEND_URL`) so `daily_job.yml` can call `/jobs/daily`. Optional: `GEMINI_API_KEY`, `GEMINI_MODEL`.
6. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Hit `/health` to wake the free instance.

## Endpoints
Every route is listed with its query parameters and body in `docs/contracts/<module>.md`; live docs at `/docs`.
Student-facing behaviour worth knowing:

- Gemini features (`/jd/analyze`, `/copilot/chat`) answer **403** `{"detail": {"code": "gemini_opted_out"}}` when the student opted out, and **503** when Gemini is not configured or fails. Nothing else depends on Gemini.
- `GET /roadmap/week` builds the week's plan the first time it is opened (or after the profile, scores or levels change). `POST /checkin` with `missed` or `partly` and `POST /roadmap/regenerate` run rescheduling; the daily job does it for everyone.
- `POST /jobs/daily` needs the `X-Job-Secret` header and does nothing when `JOB_SECRET` is empty.
- The database starts **empty**: no subjects, skills or questions are shipped, because every curated row needs a checked source. Fill `data/` (see `data/CSV_SCHEMA.md`) and import it. Until then the app shows empty states, not errors.

Other modules add a file under `app/api/<module>/` that exposes `router`; it is picked up automatically.
Use `Depends(get_current_user)` or `Depends(require_admin)` from `app/core/deps.py` to protect routes.

## Limits to know
- The rate limiter is in memory: fine for one Render instance, resets on restart.
- Tokens last 8 hours (`ACCESS_TOKEN_MINUTES`). There is no refresh token or password reset yet.
- Email is not verified at sign-up.

## Layout
- `app/api/<module>/`: routers. `app/services/<module>/`: logic. `app/models/<module>/`: tables. `app/schemas/<module>/`: request and response shapes.
- `app/services/<module>/public.py` is the only door other modules may use. `app/contracts/` holds the shared data shapes and constants.
- `planner/`: priority, scheduler, exam shift, buffer, minimum plan, backlog, risk, explanation. No FastAPI or database imports, so `evaluation/` can import it. Every weight is a named assumption in `planner/config.py`.
- `core/csv_common.py`, `services/*/csv_loader.py`, `services/student/csv_importer.py`: CSV import with source-field checks, dry run and all-or-nothing commit.
- Extra files beyond the plan: `core/csv_common.py`, `planner/allocation.py`, `services/academics/graph_service.py`, `api/learning/_helpers.py`.
