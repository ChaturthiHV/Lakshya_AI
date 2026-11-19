# Lakshya AI

Adaptive study planning for VTU engineering students: exam-aware weekly plans, automatic rescheduling, skill-gap analysis and career roadmaps.

- `frontend/` React + Vite (see `FRONTEND_NOTES.md`)
- `backend/` FastAPI + PostgreSQL (see `backend/README.md`)
- `data/` curated CSV files, each row with a source and a check date (see `data/CSV_SCHEMA.md`). **Shipped empty on purpose.**
- `evaluation/` simulation and pilot templates
- `docs/` contracts, report notes, limits, architecture diagram
- `.github/` CI, daily job, CODEOWNERS, PR template

## Quick start
```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && cp ../.env.example .env   # set JWT_SECRET
uvicorn app.main:app --reload
# second terminal
cd frontend && npm ci && npm run dev
```
Run `pytest` in `backend/` and `python -m evaluation.simulate_students` from the repo root.

## Before the demo
1. Fill the CSV files in `data/` from real, checked sources and run `python -m scripts.import_csv`.
2. Record free-plan limits and dates in `docs/limits_checked.md`; set the GitHub secrets `BACKEND_URL` and `JOB_SECRET`.
3. Put real GitHub usernames in `.github/CODEOWNERS`.
4. Run the simulation, report all metrics (including where Lakshya does worse), and run the pilot.
