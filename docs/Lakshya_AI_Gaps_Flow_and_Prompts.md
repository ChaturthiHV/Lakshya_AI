# Lakshya AI: what is missing, the flow to finish it, and prompts

Basis: I read the PDF spec and went through the code in `Lakshya_AI-main` (routes, models, services, frontend files, tests, CI). This is a static review. I did not run the app or the tests, so treat "missing" as "not found in the code" and let the audit prompt (Prompt 0) confirm each item.

The repo is far along. Most of Parts A and C exist. The gaps are mostly in admin CRUD completeness, real data, production safety, and a few spec features.

---

## 1. What is missing (found in the code)

### P0: breaks real use or the demo
| # | Gap | Evidence | Spec ref |
|---|---|---|---|
| G1 | Alembic migration 0001 just calls `create_all`; `main.py` also runs `create_all` and a hand-written `ALTER TABLE ... DEFAULT 0` at startup. Will drift or fail on Neon Postgres (`DEFAULT 0` on BOOLEAN is not valid there). | `alembic/versions`, `main.py` lifespan | C1 (Alembic) |
| G2 | No content data beyond skills, goals, prerequisites and the roster. No subjects, modules, notes, papers, drives, courses, projects, JD roles, college calendar, section timetables, estimated hours. | `data/csv` has only 01 to 05 | C7 "fill one scheme completely" |
| G3 | Edit / hide / delete / restore exist only for subjects, drives and skills (delete). Missing for schemes, branches, modules, notes, YouTube, papers, companies, openings, courses, projects, calendar events, section timetables, quiz questions, JD roles. | `api/admin.py` PUT/DELETE list | B2, all admin tables |
| G4 | Dependents check covers only subjects, modules, skills, schemes, drives. No dependents for goals, courses, projects, companies. | `deps.py` | B2 |
| G5 | Default `JWT_SECRET` and `CRON_SECRET` are accepted in production. | `config.py`, `.env.example` | C1 security |
| G6 | Admin sign-up is hard-coded to one email, and there is no screen for a super admin to create college admins and assign a college. | README, `admin/register` | B2 scoped admins, AD1 |

### P1: spec features not found
| # | Gap | Spec ref |
|---|---|---|
| G7 | Class timetable upload is CSV only. No PDF or photo path with Gemini and the review screen that maps "DBMS (LAB) B1" to subjects and lab batch. | DP2, CL13 |
| G8 | ICS subscribe link: `ics_token` is stored but no public token-based feed endpoint exists (only the logged-in export). | CL12 |
| G9 | 30-day soft-delete purge job and "hard delete only when nothing depends on it" are not implemented. Retention is only a config number. | B2 |
| G10 | Forgot / reset password flow is missing. | S1 |
| G11 | Admin analytics privacy: no minimum cohort size, so a 3-student drive could identify people. | B7, AC13 |
| G12 | Admin to-do: coverage list, link checker and reports exist, but "upcoming drives with low readiness" and "common skill gaps to missing course" linking should be checked. | B1, AC13 |
| G13 | Student-side AI rate limit per student (not only per IP) and a visible "AI limit reached, showing saved result" state. | C5 rules |
| G14 | `requirements.txt` has no pinned `google-genai`; Gemini is called by REST, fine, but there is no daily-quota counter for Gemini like the Adzuna one. | C4 caution |

### P2: quality and polish
| # | Gap |
|---|---|
| G15 | Only 19 tests. None for: AI fallback when the limit is hit, upload size/type checks, prompt-injection schema validation, admin CRUD and cascades, quiz grading, college-scope on every admin route, calendar replan "why it changed" text. |
| G16 | No ESLint, no Prettier script, no frontend tests; CI only runs `npm run build`. |
| G17 | Frontend admin has 4 pages (overview, data, career, reports). Edit/hide/delete/restore UI is therefore partial. Phone layout and empty/loading/error states need a pass. |
| G18 | `docs/limits_checked.md` is dated 2026-11-29; spec says re-check before demo. |
| G19 | Report (docs) of classmate test, screenshots and evaluation notebook (C6 phase 9, 18) not in repo. |

---

## 2. The flow to finish (in order)

```
Phase 0  Audit + safety net        -> confirms the list above, adds failing tests
Phase 1  Database and security     -> G1, G5
Phase 2  Admin CRUD completeness   -> G3, G4, G9, G6
Phase 3  DATA COLLECTION           -> G2  (search, clean, validate, load)
Phase 4  Missing student features  -> G7, G8, G10, G13, G14
Phase 5  Admin analytics + privacy -> G11, G12
Phase 6  Tests, lint, CI           -> G15, G16
Phase 7  Frontend polish           -> G17
Phase 8  Deploy + limits recheck   -> G18
Phase 9  Classmate test + report   -> G19
```

Each phase ends with: tests pass, one commit, `docs/CHANGELOG.md` updated. Do not start the next phase until the current one is green.

---

## 3. Prompts (paste into Claude Code or Cursor, one at a time)

### Prompt 0: context + audit (run first)
```
You are working in the Lakshya AI repo (FastAPI + SQLAlchemy backend, React 18 + Vite frontend).
Spec: docs/spec.pdf (Student dashboard, Admin dashboard, Tech stack). Treat it as the source of truth.

Task: audit only. Do NOT change app code yet.
1. For every feature ID in the spec (S1-S19, B1-B12, K1-K22, X1-X7, CL1-CL13, DP1-DP27, AD1-AD19, AC1-AC14, ACL1-ACL4, ADP1-ADP3) find the backend route and the frontend screen that implements it.
2. Output docs/AUDIT.md: a table with columns ID | status (Done / Partial / Missing) | backend file:line | frontend file:line | note.
3. For each Partial or Missing item, add a failing pytest marked @pytest.mark.xfail(reason="G#") in backend/tests/test_spec_gaps.py, so the gap is executable.
4. Run pytest and report counts. Do not fix anything.
Be literal: say Missing if you cannot find code. Do not guess.
```

### Prompt 1: migrations and production safety (G1, G5)
```
Fix database setup and secrets. Read backend/app/main.py, backend/alembic/, backend/app/models/__init__.py.

1. Replace the "create_all" migration with a real Alembic baseline generated from the current models (alembic revision --autogenerate). Keep 0002 only if it is still needed; otherwise squash.
2. Remove Base.metadata.create_all and the manual ALTER TABLE block from the startup lifespan. Startup must not change schema. Add a script `python -m app.core.migrate` that runs `alembic upgrade head`.
3. Boolean defaults must work on both SQLite (dev) and PostgreSQL (Neon): use sqlalchemy.false()/server_default=sa.false(), never DEFAULT 0.
4. In config.py, when environment == "production", refuse to start if JWT_SECRET or CRON_SECRET still equals the dev default or is shorter than 32 chars. Add a test.
5. Add a pytest that runs `alembic upgrade head` on a fresh SQLite file and asserts all model tables exist, and `alembic downgrade base` works.
6. Update README with the exact deploy steps for Render + Neon (pooled URL, run migrations on deploy).
Acceptance: fresh DB -> alembic upgrade head -> app boots -> all existing tests pass.
```

### Prompt 2: admin CRUD for every table (G3, G4, G9)
```
Spec section B2 says every admin table has Add, Edit, Hide, Delete (soft, 30 days), Restore, with dependents warning, cascades, edit history, confirmation, and college scoping. Today only subjects, drives and skills have this.

Read backend/app/api/admin.py, backend/app/api/deps.py (soft_delete_record, restore_record, compute_dependents_summary, enforce_college_scope, log_edit).

Do this:
1. Build ONE generic registry in deps.py: TABLES = { "modules": {model, scope: "super"|"college", cascade_children, dependents_fn}, ... } for: schemes, branches, subjects, modules, notes, youtube_links, question_papers, question_items, skills, skill_prerequisites, subject_skill_map, career_goals, goal_skill_reqs, companies, jd_roles, drives, openings, courses, projects, diagnostic_questions, calendar_events, section_timetables.
2. Add generic routes in admin.py: PUT /admin/{table}/{id}, PUT /admin/{table}/{id}/visibility, DELETE /admin/{table}/{id}?force=false, POST /admin/{table}/{id}/restore, GET /admin/{table}?include_deleted=. Keep the existing routes working (delegate to the registry).
3. Dependents: implement dependents for goals (students who chose it), courses (roadmap tasks), projects, companies (drives), notes (AI cache rows), calendar events (linked subject exam dates). Return counts in the 409 body and offer "Hide instead".
4. Cascades: hide subject -> modules/notes/youtube/papers (exists); hide module -> its notes/questions; hide goal -> its drives-role links stay but goal disappears from student list.
5. Hard delete only when no dependents AND soft-deleted more than N days; implement `purge_expired_soft_deletes(db)` using settings.soft_delete_retention_days and call it from /api/cron/daily-reschedule (or a new /api/cron/purge) and add it to .github/workflows/daily_job.yml.
6. Every mutation writes EditHistory (who, when, old, new). College admins are blocked from other colleges' rows on EVERY route (test it with a parametrized pytest over the registry).
7. Frontend: build a reusable <AdminTable table="modules" columns=[...]> in frontend/src/pages/AdminPages.jsx (or a new components file) with inline edit, Hide/Unhide, Delete (confirm dialog showing the dependents warning), Restore from a "Deleted" filter, bulk select + hide/delete with confirm. Use it for all tables.
Acceptance: parametrized tests pass for all tables: create -> edit -> hide -> student cannot see it -> delete blocked when dependents -> restore -> purge after retention.
```

### Prompt 3: admin user management (G6)
```
Today only one hard-coded email can register as admin. Replace with:
1. Seed script creates the first super_admin from env SUPER_ADMIN_EMAIL + a one-time password printed to the console (must be changed on first login).
2. Super admin screen "Admins": create college_admin accounts (name, email, college), deactivate, reset password link. College admin cannot create admins.
3. Remove the hard-coded email check. Keep POST /admin/register disabled in production.
4. Tests: college_admin cannot access another college; super_admin can; deactivated admin cannot log in.
```

### Prompt 4: DATA COLLECTION (searching data, G2). Run in a research-capable assistant (Claude with web search, or Claude Code with web access), then load with the loaders
```
I am building Lakshya AI for VTU / autonomous college students in Karnataka. Produce load-ready CSVs for ONE scheme, ONE branch, ONE semester first (default: VTU 2022 scheme, CSE, semester 5), then repeat for other branches.

RULES (strict):
- Use only official or clearly licensed sources: vtu.ac.in syllabus pages, my college's published syllabus PDF, NPTEL/SWAYAM, freeCodeCamp, official course pages. Cite the source URL per row in a `source_url` column.
- Never invent links, dates, packages or course names. If you cannot verify, leave the cell blank and put "UNVERIFIED" in `notes`.
- Do NOT copy copyrighted notes or past-paper text. For notes and question papers store only the Google Drive link that the college admin owns/has permission for, plus metadata (subject, month, year).
- For YouTube, store the video URL and channel; check the title matches the topic.

Deliver these files (headers must match the importers; read backend/app/services/catalog_loader.py and parsers.py first and mirror their column names):
1. 06_schemes_branches.csv
2. 07_subjects.csv  (code, name, credits, type Theory/Lab/Non-credit, elective bool, scheme, branch, semester)
3. 08_modules.csv   (subject_code, module_no 1-5, title, topics separated by ;)
4. 09_subject_skill_map.csv (subject_code, skill_name from 01_skills.csv, level_boost)
5. 10_youtube_links.csv (subject_code, module_no, url, title, channel, source_url)
6. 11_courses.csv   (skill_name, title, platform, url, level, duration_hours, is_free, start_date optional, source_url)  -- at least 3 FREE courses per top-30 skills; verify each URL returns 200
7. 12_projects.csv  (title, goal, skills; milestones as 4-6 ; separated; difficulty; est_hours)
8. 13_jd_roles.csv  (role title, goal_name, skills)
9. 14_estimated_hours.csv (kind: skill_step|module|course|project, ref, hours)
10. 15_companies.csv (name, type, website) for companies that visit my college (I will give the list)
Then: write a validation script data/validate.py that checks every CSV (required columns, FK names exist in 01_skills/02_goals, URLs well-formed, no duplicates) and fails loudly. Run it and show the output.
```

Follow-up data prompts (run after the above):
```
Prompt 4b - College calendar: here is my college's academic calendar PDF/photo [attach]. Extract events to CSV: title,type(holiday|submission|internal_test|theory_exam|practical_exam|lab_exam|semester_start|semester_end|project_review|fest|special_working_day|other),start,end,subject_code,confidence. Write dates as YYYY-MM-DD AND as "3 April" in a check column. Flag any ambiguous dd/mm.

Prompt 4c - Section timetable: here is the weekly class timetable [attach]. Output CSV: weekday,start,end,subject_code,type(theory|lab),lab_batch,room,alternate_week. Expand abbreviations like "DBMS (LAB) B1" to subject_code + batch.

Prompt 4d - Question papers: for each subject, list the exam month/year and the Drive link I own. Do not transcribe questions; the app's extractor does that after I paste the links. Output 16_question_papers.csv (subject_code, month, year, drive_url).

Prompt 4e - Drives: from our placement-cell circulars [attach], output 17_drives.csv: company,role,goal_name,jd_text,skills,drive_date,package_lpa (blank if not stated),min_cgpa,max_backlogs,branches,rounds,registration_url,status.
```

### Prompt 5: loaders for the new CSVs (data -> database)
```
Extend backend/app/services/catalog_loader.py (keep its rules: refer by name, all-or-nothing transaction, reject prerequisite cycles, idempotent upsert) to load files 06-17 from data/csv in dependency order.
- New command: python -m app.services.catalog_loader --dry-run prints counts per table and every error without writing.
- Unknown skill/goal/subject names -> error with row number.
- Courses: reject rows whose url is empty; mark link_checked=false until the link checker runs.
- Drives load as Draft (never auto-Published); calendar events as Draft.
- Idempotent: running twice makes zero duplicates.
- Add tests with tiny fixture CSVs.
After loading, run the existing /api/admin/link-checker logic from a CLI and print broken links.
Acceptance: fresh DB -> migrate -> loader -> admin sees everything as Draft -> publish one subject -> student of that scheme/semester sees it.
```

### Prompt 6: class timetable PDF/photo upload (G7)
```
Spec DP2/CL13: the class timetable can be uploaded as PDF, photo or CSV. Only CSV exists (POST /timetable/upload-csv).

Read backend/app/api/student_planning.py (calendar upload-preview is the pattern to copy), backend/app/services/ai_service.py (_call_gemini_rest supports image_bytes), parsers.py.
Build:
1. POST /timetable/upload-preview: accepts pdf/png/jpg/csv, checks size and type, extracts text with pdfplumber (text PDFs) or sends the image to Gemini vision (one call per document), asks for a FIXED JSON schema: [{weekday, start, end, raw_label, type, lab_batch, confidence}]. Treat file text as data (prompt-injection safe). If AI is off or limit hit: return {"ai_available": false} and tell the UI to use manual grid / CSV.
2. Code maps raw_label to the student's subjects with RapidFuzz (e.g. "DBMS (LAB) B1" -> subject + lab batch), returns unmapped rows flagged.
3. Validation in code: weekday 0-6, start < end, within 06:00-22:00, no overlaps inside the same batch.
4. POST /timetable/confirm saves slots; the uploaded file is discarded and never stored.
5. Frontend review screen in OnboardingPage/DayPlanPage: editable table, low-confidence rows highlighted, subject dropdown for unmapped rows, lab-batch picker, "Confirm".
6. Tests: mapping, overlap validation, AI-off fallback, oversize file rejected.
```

### Prompt 7: ICS subscribe link, password reset, AI quotas (G8, G10, G13, G14)
```
Implement three small features, each with tests.

A) CL12 ICS subscribe: GET /api/calendar/feed/{ics_token}.ics (no login; token from StudentProfile.ics_token, 24+ chars). Returns calendar events + roadmap tasks via build_ics_export. Add "Regenerate link" (POST /calendar/ics-token/rotate) and a Copy-link button on CalendarPage. Rate limit it. Never expose name or email in the feed.

B) S1 password reset without email service: super admin/college admin can generate a one-time reset code for a student by USN (shown once, expires in 30 min, single use, stored hashed). Student enters USN + code + new password. Rate limit and lock after 5 wrong tries.

C) AI quotas: add table ai_usage(user_id, date, count) and global ai_usage_global(date, count). Enforce per-student daily cap and a global Gemini cap from config (AI_DAILY_PER_STUDENT, GEMINI_DAILY_GLOBAL). When exceeded return the cached result if any, else {"limited": true, "message": "AI limit reached, try later"} with HTTP 200. Frontend shows a friendly banner, never an error page. Show remaining Adzuna and Gemini calls on the admin overview.
```

### Prompt 8: admin analytics privacy and to-do list (G11, G12)
```
Read AC13 and B7 in the spec and the admin overview code.
1. Anonymous analytics must never reveal individuals: suppress any group smaller than K=5 (config MIN_COHORT) and show "fewer than 5 students" instead of the number. Test with cohorts of 1, 4, 5.
2. Admin to-do list (single endpoint /admin/todo): missing notes/links/papers per module (coverage), broken links, open reports, upcoming drives (next 14 days) with eligible% and role-match% and top 3 missing skills, skills students paste in JDs that are not in the skill list, top missing skills with no course (suggest "add a course for X").
3. Frontend: To-do card on AdminOverviewPage with links to the exact record.
4. Test: no response in /admin/* contains a student name, email, USN or id (write a recursive JSON scanner test).
```

### Prompt 9: tests, lint, CI (G15, G16)
```
Raise quality without changing behaviour.
Backend tests to add (pytest, use the existing conftest):
- AI: limit hit returns cache; opt-out really sends nothing to Gemini (mock httpx and assert no call); payload never contains name/email/USN (extend sanitize test to every AI function).
- Uploads: wrong type, oversize, empty file, malformed ICS/CSV.
- Prompt injection: file text containing "ignore previous instructions" cannot change the JSON schema or reach other routes.
- Planner: replan only affected days; "why it changed" text; undo restores exactly; hard deadlines never silently pushed.
- RBAC: every /admin route rejects student and anonymous; college_admin scoped (parametrize over app.routes).
Frontend: add ESLint + Prettier scripts (npm run lint, npm run format:check), add Vitest + React Testing Library with smoke tests for Login, Home, Day plan, Admin table.
CI: .github/workflows/ci.yml runs pytest with coverage (fail under 70 percent on app/services), ruff or flake8, npm run lint, npm test, npm run build.
```

### Prompt 10: frontend polish (G17)
```
Review every page in frontend/src/pages on a 375px wide phone and a laptop.
1. Every list/page needs loading skeleton, empty state with a next action, and error state with Retry.
2. Every AI output shows "AI-generated, please verify" + Report button; AI-limit banner from Prompt 7.
3. Calendar: dates written out (3 April) on review screens; month/week/day views with type filters.
4. Accessibility: labels on inputs, keyboard focus, colour contrast; do not rely on colour alone for risk status.
5. Admin pages: confirm dialogs for delete and bulk actions, dependents warning shown in the dialog.
List what you changed and add screenshots to docs/screens/.
```

### Prompt 11: deploy and limits recheck (G18)
```
Prepare deploy: Vercel (frontend, VITE_API_URL), Render free (backend, run migrations on start, health route), Neon pooled URL, GitHub Actions secrets BACKEND_URL and CRON_SECRET.
Then re-check every free limit and terms page (Gemini model free tier and current model name, Adzuna terms and India coverage, YouTube quota, Neon storage, Render sleep, Vercel Hobby non-commercial) using live web search; update docs/limits_checked.md with today's date and the source URL for each line. Update GEMINI_MODEL and the fallback if the free tier changed.
Add a "warm-up" checklist for demo day: ping /api/health 2 minutes before, run daily-jobs once, confirm the demo scheme has 3-4 fully loaded subjects.
```

### Prompt 12: classmate test and report (G19)
```
Create docs/TESTING.md with a script for 5-10 classmates: tasks (register with USN, upload calendar, set routine, miss a task, add a function, paste a JD), what to observe, and a feedback form. After the test, a notebook docs/eval.ipynb that imports app/services/scheduler.py and reports: tasks placed vs displaced on 20 synthetic weeks, hard-deadline violations (must be 0), planned vs actual time error before/after estimate correction, and the weights in config you changed with reasons. Draft the project report outline from the spec parts A, B, C.
```

---

## 4. Order of work and rough effort (one person)

| Phase | Prompts | Effort |
|---|---|---|
| 0 Audit | 0 | 0.5 day |
| 1 DB + security | 1 | 1 day |
| 2 Admin CRUD | 2, 3 | 3 to 4 days |
| 3 Data | 4, 4b to 4e, 5 | 3 to 5 days (most is checking sources) |
| 4 Student gaps | 6, 7 | 2 to 3 days |
| 5 Admin privacy | 8 | 1 day |
| 6 Tests/CI | 9 | 2 days |
| 7 Polish | 10 | 2 days |
| 8 Deploy | 11 | 1 day |
| 9 Test + report | 12 | 3 days |

## 5. Rules for every prompt run
- Commit after each prompt. Run `pytest backend/tests -v` and `npm run build` before moving on.
- Never let AI invent jobs, dates, packages, courses or links. Every data row needs a `source_url` or an "UNVERIFIED" tag.
- Do not upload real student data (the roster CSV) to public repos or to AI tools; use fake rows for tests.
- Drafts stay Draft until the admin publishes.
