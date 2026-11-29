# Free-Plan Limits & Terms Checklist

Last checked: 2026-11-29

| Service | Free Tier Limit | Mitigations in Lakshya AI |
|---|---|---|
| **Google AI Studio (Gemini API)** | Per-project RPM/RPD limits vary by model and can change without notice. Free tier content may be used by Google (disclosed in student consent text). | Every AI output cached in `ai_cache`; quizzes & translations generated once per module; college calendar read once; pseudonym ID only; fallback model + graceful cached/offline fallback; opt-out switch. |
| **Neon PostgreSQL** | ~1 GB storage on free plan (pooled connection). | Stores text, IDs, and events only — never uploaded PDF/image files. Uploaded calendars/timetables discarded right after extraction. |
| **Vercel Hobby** | Personal, non-commercial use. | Single React 18 + Vite SPA. |
| **Render Free Web Service** | Sleeps when idle (~60s cold start). | Warm `/api/health` before demos; GitHub Actions job uses long timeout + retry. |
| **Adzuna Job API** | ~1,000 calls/month free key (evaluation/attribution terms apply). | Max 1 fetch per career goal per day via GitHub Actions, shared across all students; quota counter tracked in DB. |
| **Google Drive / YouTube** | Public link viewer (`Anyone with the link`) & YouTube embeds. | Zero file storage cost; periodic link checker flags broken IDs to admin. |
| **GitHub Actions** | Free minutes on public repo. | Daily cron for job fetch, daily reschedule, and link check. |
