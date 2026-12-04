# Lakshya AI: what changed and what you must do

## 1. What was wrong, and what I changed

| Symptom you saw | Real cause in the code | Fix |
|---|---|---|
| Answers look short / not like AI | Every feature silently fell back to a hardcoded template when Gemini failed, and nothing told you | Orange "basic version, not real AI output" banner with the exact reason (quota, wrong key, wrong model...) on explanations, doubts, flashcards, quiz, courses, projects, jobs |
| A single bad call disabled good models | A model was blacklisted for the whole server run after one timeout or one 400 error, and the first call had only a 10 s timeout | Only a truly missing model is blacklisted; timeouts are 45 s (90 s for long outputs / web search); key sent in a header, not the URL |
| Explanations hard to understand/remember | One template: overview, bullets, example. No mnemonic, no diagram, markdown stripped | New structured explanation: short answer, plain-words explanation, analogy, **Mermaid diagram**, key points, **mnemonic**, worked example, common mistakes, exam tip, "test yourself". "Explain Differently" now really changes the style |
| Doubts answered badly | Doubt chat reused the explainer with "Module 1" hard-coded and the first 4500 characters of notes | Own doubt mode: direct answer first, only the note passages that match your question, says when notes don't cover it |
| Flashcards not like flashcards | Prompt asked for "concise definitions"; fallback was `"{topic}: Key concept & rule"` | Mixed active-recall cards: question, fill-in-the-blank, compare, why/predict, mnemonic; hint on the front, memory trick on the back; real fill-in-the-blank fallback |
| Quiz content weak | One-line explanations, easy distractors | Explanation says why the right option is right and why the others are wrong; plausible distractors; banner if only part of the quiz was AI-written |
| Mock paper not generated | It only reused stored/web-found PYQs and returned "empty" if there were fewer than 10 | Real PYQs first; any module without them is written by AI (marked "AI-written"); new **AI-Predicted Paper** button |
| Courses/projects/JD roles never update | Results were cached forever by profile; fallback invented fake "upcoming cohort" dates; job-search failure said "already checked today" | Cache refreshes every ISO week and whenever your profile changes; courses use live web search for real links/dates (search links, never invented dates, when AI is down); projects are more specific (tech stack, sizes); job refresh now reports failures honestly |
| Security | A real-looking Gemini key was committed in `.env.example` | Removed (see step 1 below) |

New endpoint: `GET /api/student/academic/ai/health` (logged in) tests the AI connection and tells you what is wrong.

## 2. What YOU must do (in this order)

1. **Revoke the old Gemini key.** The zip had a key in `.env.example` (starts `AQ.Ab8R...`). If this repo is on GitHub, assume it is leaked. Go to https://aistudio.google.com/apikey, delete it, create a new one.
2. **Backend env vars** (local `backend/.env` AND your host, e.g. Render > Environment):

| Variable | Value |
|---|---|
| `GEMINI_API_KEY` | the NEW key |
| `GEMINI_MODEL` | `gemini-flash-latest` (alias that follows the current Flash model) |
| `GEMINI_FALLBACK_MODEL` | `gemini-flash-lite-latest` |
| `GROQ_API_KEY` | free key from https://console.groq.com (second AI that takes over when Gemini hits its free quota; strongly recommended) |
| `CRON_SECRET` | a long random string (not `dev-cron-secret`) |
| `JWT_SECRET` | a long random string (not the dev default) |
| `DATABASE_URL` | your Neon connection string (unchanged) |
| `CORS_ORIGINS` | your real frontend URL(s) |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `YOUTUBE_API_KEY` | optional, only if you use them |

3. **GitHub > Settings > Secrets > Actions**: `BACKEND_URL` (your backend URL, no trailing slash) and `CRON_SECRET` (same value as on the backend). The daily 06:00 IST job that refreshes job openings needs both.
4. **Frontend**: new dependency `mermaid` (draws the diagrams).
   ```powershell
   cd frontend
   npm install
   ```
   Commit the updated `package-lock.json`. CI uses `npm ci`, which fails if the lock file is out of date.
5. Restart/redeploy the backend, then the frontend.
6. **Check the AI connection.** Log in, open the browser console (F12) and run:
   ```js
   fetch('/api/student/academic/ai/health',{headers:{Authorization:'Bearer '+localStorage.getItem('lakshya-token')}}).then(r=>r.json()).then(console.log)
   ```
   `gemini_ok: true` means the key and model work. If false, `error` says why (for example HTTP 429 = free quota used up, HTTP 400/403 = bad key).
7. Try each feature once: Explain a topic (diagram + mnemonic), Ask a doubt, Make Flashcards, Quiz, Mock Paper (both buttons), Courses and Projects ("Update" buttons), Jobs refresh. An orange banner means that feature is NOT using real AI, and shows why.

## 3. Things to know
* No database migration is needed. New AI results use new cache keys, so old cached answers are simply not reused.
* Gemini free tier has daily limits. One 30-question quiz = 2 calls; mock paper, courses and each explanation = 1 call. With a Groq key most features keep working when Gemini runs out. Web-search features (finding PYQs online, job openings, live course search) use Gemini only.
* Diagrams occasionally fail to render; the diagram code is shown instead, and "Explain Differently" gives a new one.
* I could not run the full app or the frontend build in my sandbox (no internet). I checked that every changed Python and React file compiles, and tested the new AI logic with a fake model. Please run `pytest backend/tests` and `npm run build` once on your side. The new tests are in `backend/tests/test_ai_features.py`.
