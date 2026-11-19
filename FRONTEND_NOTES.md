# Lakshya AI frontend: notes for the team

Drop `frontend/` into the repo root (`lakshya-ai/frontend/`). Run `npm ci`, then `npm run dev`.
`npm run lint` and `npm run build` pass. The app has not been run against a live backend yet.

## 1. What changed from the uploaded zip

| Uploaded file | Now |
|---|---|
| `pages/Home.jsx` | `pages/student/LandingPage.jsx` |
| `pages/Login.jsx` (Supabase) | `pages/student/LoginPage.jsx` (FastAPI JWT) |
| `pages/Roadmaps.jsx` (hard-coded demo graph) | `components/academics/PrereqGraph.jsx` + `pages/academics/GraphPage.jsx` (real data from the API) |
| `lib/supabase.js` | removed; replaced by `api/client.js` |
| `components/Logo.jsx`, `Icons.jsx` | `components/ui/` |
| `components/Navbar.jsx`, `Footer.jsx` | `components/ui/PublicNav.jsx`, `PublicFooter.jsx` |
| `Hero`, `HeroIllustration`, `StudentIllustration`, `FeatureStrip`, `HowItWorks`, `BuiltFor`, `DashboardPreview` | `components/student/landing/` |
| `components/Avatar.jsx`, `Testimonials.jsx` | removed (invented students and quotes) |
| `App.jsx`, `main.jsx`, `index.css` | same paths, rewritten for auth and auto-collected routes |
| `package.json` | `@supabase/supabase-js` removed; ESLint 9 flat config; `package-lock.json` generated |

Removed because the plan's no-fake-data rule forbids them: "Trusted by 1,000+ students", "85% completion", "4.8/5",
three invented testimonials, the named "Ananya" dashboard, hard-coded subject/skill levels, and footer social links that
pointed to `#`. The dashboard preview on the landing page stays but is labelled "Illustration only".

## 2. Files added beyond section 6 (add them to section 6 and CODEOWNERS as student-owned)

`components/ui/`: Alert, Field, Icons, Logo, PublicNav, PublicFooter. `components/student/landing/` (7 files).
`pages/student/LandingPage.jsx`, `hooks/useAsync.js`, `public/` (logos, favicon), `vercel.json` (SPA rewrite, so deep links
like `/app/roadmap` survive a refresh on Vercel).

## 3. Decisions the team must confirm

1. **Auth transport.** The plan allowed cookie or header. The frontend uses `Authorization: Bearer`, token kept in
   `sessionStorage`. If the backend chooses httpOnly cookies instead, only `api/client.js` and `AuthContext.jsx` change.
2. **Consent flag.** `GET /auth/me` must return `consent_answered` (bool). The consent modal shows while it is `false`.
3. **Gemini opt-out error.** Gemini endpoints must answer with HTTP 403 and `detail: {"code": "gemini_opted_out", "message": "..."}`.
   JD analysis then falls back to manual skill picking; the copilot shows a disabled state.
4. **Roles.** `GET /auth/me` returns `role: "student" | "admin"`.

## 4. API the frontend calls (backend must provide this)

Errors: FastAPI default `{"detail": "text"}` or `{"detail": {"code": "...", "message": "..."}}`. All routes except
`/auth/register` and `/auth/login` need the bearer token.

### student
| Method and path | Request | Response |
|---|---|---|
| POST `/auth/register` | `{name, email, password}` (the form also asks to verify email and confirm password; those two are checked in the browser only; `usn` is optional) | 201 |
| POST `/auth/login` | `{email, password}` | `{access_token}` (429 when rate limited) |
| POST `/auth/logout` | | 204 |
| GET `/auth/me` | | `{id, name, email, role, consent_answered}` |
| GET `/consent` | | `{text}` (from `data/consent/consent_text.md`) |
| POST `/consent` | `{gemini_allowed}` | 204 |
| GET `/profile` | | `{branch, semester, interests[], weekly_hours, career_goal_id, pseudonym_id, gemini_allowed}` |
| PUT `/profile` | same fields except pseudonym_id and gemini_allowed | profile |
| GET `/profile/skill-levels` | | `[{skill_id, name, level}]` (level 0-4 or key: none, beginner, developing, competent, proficient) |
| GET `/assessment/quiz?goal_id=` | | `{attempt_id, questions:[{question_id, skill_id, skill_name, question, options:{a,b,c,d}}], skills?}` (never the answers) |
| POST `/assessment/submit` | `{attempt_id, answers:[{question_id, option}], self_ratings:[{skill_id, rating 1-5}]}` | `{score, levels:[{skill_id, name, level}]}` |
| GET `/assessment/attempts` | | list |
| GET `/dashboard` | | `{today:{date, tasks[]}, risk:{status, reasons[]}, attendance_alerts[], progress:{completion_rate}}` |
| GET `/reminders` | | `[{id, message, created_at, read}]` |
| POST `/reminders/{id}/read`, `/reminders/read-all` | | 204 |
| POST `/jd/analyze` | `{jd_text, role_title}` | `{analysis_id, skills:[{skill_id, name, score, importance}]}` |
| POST `/jd/save` | `{analysis_id, role_title, skills:[{skill_id, importance}]}` | `{analysis_id}` |
| GET `/jd/{id}/role-gap` | | `{must_have[], good_to_have[], covered[]}` each `[{skill_id, name}]` |
| GET `/admin/import/datasets` | | `[{name, required_columns[]}]` |
| POST `/admin/import/dry-run?dataset=` | multipart `file` | `{rows_total, rows_valid, rows_rejected, errors:[{row, field, message}]}` |
| POST `/admin/import?dataset=` | multipart `file` | `{rows_written}` |

### academics
| Method and path | Response |
|---|---|
| GET `/subjects` | `[{subject_id, code, name, credits, type, scheme_year, difficulty, exam_date, internal_score, assignment_score, internal_date, assignment_date, modules?}]` |
| PUT `/subjects/{id}/inputs` | body: `{difficulty, internal_score, assignment_score, exam_date, internal_date, assignment_date}` |
| GET `/attendance` | `[{subject_id, subject_name, held, attended, percentage, threshold, alert, classes_needed}]` |
| PUT `/attendance/{subject_id}` | body: `{held, attended}` |
| GET `/branches` | `[{code, name, supported}]` |
| GET `/career-goals?branch=` | `[{goal_id, name, description?}]` |
| GET `/graph?goal_id=` | `{nodes:[{id, label, type: subject/skill/goal, level, locked}], edges:[{from, to}]}` |
| GET `/skill-gap` | `{goal_name, items:[{skill_id, name, current_level, target_level, status: missing/weak/ok, high_priority, blocked_by[]}]}` |
| GET `/skill-gap/feasibility?target_date=` | `{feasible, required_hours, available_hours, message}` |
| GET `/skills` | `[{skill_id, name}]` |
| GET `/courses/suggestions?fit=true` | `[{skill_id, name, courses:[{course_id, title, provider, url, duration_hours, cost, level, language, date_checked}]}]` |

### planning
| Method and path | Response |
|---|---|
| GET `/roadmap/week?start=` | `{week_start, buffer_minutes, min_plan, days:[{date, tasks:[{task_id, title, subject_name, kind: academic/career/buffer, minutes, status: pending/done/partly/missed, link}]}]}` where `link` is learning's `{title, url, duration_min}` or null |
| POST `/roadmap/regenerate` | 204 |
| PUT `/roadmap/min-plan` | body `{enabled}` |
| GET `/roadmap/tasks/{id}/why` | `{summary, parts:[{label, value}]}` |
| POST `/checkin` | body `{task_id, status: done/partly/missed}` |
| GET `/progress` | `{completion_rate (0-1), velocity, snapshots:[{date, planned, completed}]}` |
| GET `/risk` | `{status: "On Track"/"At Risk"/"Critical", reasons[]}` |

### learning
| Method and path | Response |
|---|---|
| GET `/resources?subject_code=&level_match=` | `[{link_id, title, url, link_type, provider_or_channel, level, language, duration_min}]` |
| GET `/resources/vtu` | `[{title, url, resource_type}]` |
| GET `/projects?level_match=` | `[{project_id, title, project_type, difficulty_level, min_semester, description, repo_url, licence, skills[]}]` |
| GET `/projects/recommended` | same plus `reason` |
| POST `/copilot/chat` | body `{message}` -> `{reply}` |
| GET `/copilot/history` | `[{role, content}]` |
| GET `/copilot/recovery` | `{message, source: gemini/template}` |

## 5. Landing page restyle (blue design)

Home page, public nav and logo now follow `Lakshya__Study_Smarter__Build_Your_Future.png`. Hero art (`hero-student.webp`) and the
banner photo (`banner-students.webp`) are crops of that design. `DashboardPreview`, `HeroIllustration` and `StudentIllustration`
were deleted; the "Honest by design" card was dropped because the design has no such block. New tokens: `lk-*` colours, `font-serif`
(Source Serif 4) and `font-ui` (Inter) in `tailwind.config.js`. The rest of the app keeps its green theme for now.

## 6. Backend status

`backend/` now has login, sign-up, logout, `/auth/me` and `/consent`. See `backend/README.md`. Contract decisions 1-4 in section 3 are implemented as written.


## 5. Redesign update

Theme moved to the blue design (tokens `brand`, `navy`, `ink`, `mist` remapped in `tailwind.config.js`; headings use Playfair Display). Logo is now an SVG mortarboard plus the "Lakshya" wordmark. The fixed footer bar is gone; a static slim footer shows on login and register only. Login = Email, Password. Register = Name, Email, Verify email, Password, Confirm password. New student-owned file: `components/ui/AuthCard.jsx`. Backend: `usn` is now optional in `RegisterIn` and the duplicate-USN check runs only when one is sent.

---
## Update: backend now implemented
All endpoints in section 4 exist (`docs/contracts/*.md`). Changes from the notes: `listJD` was removed (no list endpoint); `getToday` (`GET /roadmap/today`) and `getCourses` (`GET /courses`) are now served. Extra response field `notes` on `GET /roadmap/week` (list of plain sentences: setup hints, exam-shift banner); the UI may show it. Use `alembic upgrade heads` (plural).
