# Lakshya AI (React + FastAPI + Postgres/SQLite)
## Install once
- Python 3.11+ and Node.js 20+ (nodejs.org)
- Backend: python -m venv .venv ; source .venv/bin/activate (Windows: .venv\Scripts\activate) ; pip install -r backend/requirements.txt
- Frontend: cd frontend ; npm install
## Run (two terminals, project root for the first)
1. uvicorn backend.main:app --reload
2. cd frontend ; npm run dev     -> open http://localhost:5173
## Production style (one server)
cd frontend ; npm run build ; then uvicorn backend.main:app serves frontend/dist at http://127.0.0.1:8000
## Test: pytest
## Supabase
- Database: set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:6543/postgres
- Login: set SUPABASE_JWT_SECRET (backend) and copy frontend/.env.example to frontend/.env.local
Optional: GEMINI_API_KEY (Copilot, only with the consent checkbox), ADMIN_IDS (comma-separated user ids for CSV import). Keep secrets out of git.
## Stack
Vite, React, React Router, Tailwind, Recharts, @xyflow/react, date-fns, supabase-js | FastAPI, SQLAlchemy, psycopg, PyJWT, NetworkX, pytest
## Email verification and Google sign-in
- Verification: set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, MAIL_FROM and APP_URL. Without SMTP_HOST the link is printed in the backend terminal.
- Google: create an OAuth Web client in Google Cloud Console (origin http://localhost:5173). Set GOOGLE_CLIENT_ID for the backend and VITE_GOOGLE_CLIENT_ID in frontend/.env.local.
