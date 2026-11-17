# Lakshya AI backend (login and sign-up)

FastAPI + SQLAlchemy + Alembic. Passwords use argon2, sessions use JWT with a server-side revoke list.

## Run locally
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env          # set JWT_SECRET; keep AUTO_CREATE_TABLES=true for a quick start
uvicorn app.main:app --reload    # http://localhost:8000/docs
pytest                           # 17 tests
```
Frontend: `VITE_API_URL=http://localhost:8000` (already the default in `frontend/.env.example`).

## Production (Neon + Render)
1. `DATABASE_URL` = Neon **pooled** string. `MIGRATION_DATABASE_URL` = Neon **direct** string.
2. `APP_ENV=prod`, `JWT_SECRET` (32+ chars), `CORS_ORIGINS` = your Vercel URL, `TRUST_PROXY=true`.
3. `alembic upgrade head`, then create the first admin: `ADMIN_PASSWORD=... python -m scripts.seed_admin --email you@college.edu --name "Your Name"`.
4. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Hit `/health` to wake the free instance.

## Endpoints
| Method and path | Notes |
|---|---|
| POST `/auth/register` | `{name, email, usn, password}` -> 201. 409 if email or USN exists. USN is checked against the VTU format. |
| POST `/auth/login` | `{email, password}` -> `{access_token, token_type, expires_in}`. 401 is the same for wrong password and unknown email. 429 with `Retry-After` after 5 failed tries per email (30 per IP) in 15 minutes. |
| POST `/auth/logout` | 204. Revokes that token. |
| GET `/auth/me` | `{id, name, email, role, consent_answered}` |
| GET `/consent`, POST `/consent` | Text from `data/consent/consent_text.md`; `{gemini_allowed}` -> 204. |
| GET `/health` | Warm-up check. |

Other modules add a file under `app/api/<module>/` that exposes `router`; it is picked up automatically.
Use `Depends(get_current_user)` or `Depends(require_admin)` from `app/core/deps.py` to protect routes.

## Limits to know
- The rate limiter is in memory: fine for one Render instance, resets on restart.
- Tokens last 8 hours (`ACCESS_TOKEN_MINUTES`). There is no refresh token or password reset yet.
- Email is not verified at sign-up.
