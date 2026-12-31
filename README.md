# Lakshya AI — Academic and Career Balance Planner

**Student Email for Demo:** chaturthihv285@gmail.com 

**Password:** chat1234

One app with two dashboards:
- **Student Dashboard**: Auto-loaded subjects (VTU / Autonomous), embedded Google Drive notes & YouTube videos, AI concept explainer / quiz / regional translation (always on, with pseudonym ID privacy), question bank with repeat counts, claimed vs verified skills, NetworkX prerequisite graph, on-campus drives & Campus Fit, off-campus openings, paste-a-JD analyzer, top 10 free courses, project recommender, dynamic calendar (PDF/Image/ICS/CSV upload with review screen), 7-layer IST daily timetable, life-event rescheduling with preview & undo, time budget feasibility, and Copilot.
- **Admin Dashboard**: Role-gated (`college_admin`, `super_admin`), Add/Edit/Hide/Soft-Delete (30 days)/Restore, dependents warning, cascading hide, edit history & undo, Drive notes + Extract Text for AI, question paper extraction & side-by-side review screen, cycle-checked prerequisites, anonymous placement analytics, reports inbox, bulk CSV dry-run, link checker, college calendar & section timetables.

## Local Development

### 1. Backend (FastAPI + SQLAlchemy + Alembic)
```bash
cd backend
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload --port 8000
```
API runs at `http://127.0.0.1:8000` (Swagger docs at `/docs`).

### 2. Frontend (React 18 + Vite + Tailwind CSS)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. You land on the Login / Register page (Student and Admin tabs).

**Registration**
- Student: pick Semester, Branch, search your USN; name, phone and email fill in from `data/csv/05_student_roster.csv` (loaded automatically on backend start), then set a password.
- Admin: only Chaturthi (chaturthihvphotos@gmail.com) can register; she sets her own password.
- If you already have a `lakshya_dev.db`, delete it (or run `alembic upgrade head`) so the new columns/table exist.

There are no demo accounts. The student list comes from the college sheet and the admin is Chaturthi, who registers on first use.

### Starter catalog (skills, career goals, prerequisites)
`data/csv/` holds the starter catalog for CSE, ISE, AIML, AIDS, ECE, Mechanical, CSD and CSBS:
181 skills, 70 career goals, 597 goal-skill requirements (levels 1-5) and 182 skill prerequisites.
```bash
cd backend
python seed.py                              # seeds demo data, then loads data/csv
python -m app.services.catalog_loader       # (re)load only the CSVs into an existing database
```
Rows refer to each other by name, the load is all-or-nothing, prerequisite cycles are rejected, and re-running
updates matching rows instead of duplicating them. Edit the CSVs and run the loader again to change the catalog.

**The catalog now loads itself.** On every backend start the CSVs are loaded add-only: missing skills, goals, goal-skill rows and
prerequisites are created, and rows that already exist (admin edits, hidden or deleted rows) are never touched. Use
`python -m app.services.catalog_loader` when you want the CSV values to overwrite the database.

### Skill gaps, role gaps and the verification quiz
- **One rule for "known":** a skill counts as known only after its quiz is passed at Intermediate or above. Ticking a skill records it as
  *quiz pending* and it stays in the gap. The same rule feeds career-goal gaps, on-campus drives, off-campus openings, pasted JDs,
  courses, projects and the roadmap.
- **On-campus and off-campus roles:** the free-text "technical skills" (e.g. `Java or Python, SQL, DSA, OOP`) are matched to the catalog
  (`resolve_requirement_terms` in `graph_matching.py`). "A or B" means either one is enough, `DSA` expands to Data Structures + Algorithms,
  and terms that are not in the catalog (Jira, MS Office) are listed as "not tracked" instead of guessed.
- **"I know this"** on any gap skill opens a 30-question verification quiz (`GET /diagnostic/{id}?mode=verify`: 6 easy, 9 medium, 15 hard).
  Pass = 60% overall and 40% on the hard questions; passing moves the skill to known, failing leaves it in the gap.
  Skills already known get the balanced ranking quiz (`mode=level`: 10 easy, 10 medium, 10 hard).
- A finished quiz attempt cannot be submitted again (the feedback shows the right answers).

### Skills & gap page (student)
Skills and career goals are chosen once, at sign-up or in Profile (Profile → *Edit skills, timetable & calendar*). The Skills & gap page never asks for them again; it has five tabs:
1. **My skills & quizzes**: only your own skills. Take a quiz, see last score, attempts and the **topics to focus on**. *Retake with new questions* always generates fresh AI questions (no repeats from your last attempts); *Practice weak topics* leans the new quiz on the topics you missed.
2. **Skill gap**: for each career goal, the skills you passed and the ones still to learn (quiz-verified, same "known" rule as before).
3. **Roadmap**: staged learning path for the gap. Each skill shows which of your known skills it builds on, topics to study, and weak topics to revise first. The prerequisite graph is optional (Show graph).
4. **Quiz history**: every finished skill quiz with score, weak topics, full question review and a retake button.
5. **Starred questions**: quiz questions you starred from a quiz result or a history review.

There is no Beginner / Intermediate / Advanced ranking in the UI: a quiz is a score plus pass / needs practice (60% overall and 40% on the hard questions to pass). A weaker retake never removes a skill you already passed.
API additions: `GET /career/diagnostic/{id}?focus=Topic1,Topic2`; quiz submit and `/career/skills` now return `weak_topics`, `topic_breakdown`, `last_score_pct`, `attempts`.

### On-campus companies (admin)
Admin → Career → Drives: add, edit, hide or delete a company with **company name, domain, job role(s), job description, technical skills and other skills**. The same details show on the Admin Overview (companies table) and on the student's *On-campus drives* tab.
To bulk-load the 2026 recruiter list from the spreadsheet (safe to re-run, it updates instead of duplicating):
```bash
cd backend
python -m app.services.campus_recruiters_loader            # uses data/Campus_Recruiters_2026.xlsx
```


### Profile (student and admin)
The **Profile** link in the sidebar (and the Profile button at the top) opens a full page at `/profile`.
- Everyone: edit name and phone, change password. Email (sign-in ID) and USN are read-only.
- Students edit section, lab batch, CGPA, backlogs, study hours, placement mode and career goals, and can delete their account. Their name, phone, email, USN, scheme (VTU 2022 or Autonomous 2025), branch and semester are set by the admin only; when a new semester starts the admin moves each batch up (Admin > Students > Batches).

### Subject rules and priority
`backend/app/services/subject_policy.py` holds both rules and runs on every backend start:
- **Not offered:** CSE sem 5 has no Unix System Programming (BCS515C) or Distributed Systems (BCS515D). They are hidden for CSE and never re-imported (ISE still has them). Add more `(branch, sem, code)` entries to `EXCLUDED_SUBJECTS` for other cases.
- **Priority 1-10 for every department** (CSE, ISE, AIML, CSD, CSBS, ECE): core subjects such as DSA, DBMS, OS, ADA and CN rank highest; research, environmental, UHV, IKS and NSS/Yoga rank lowest. Students see it on Home and Study; admins see it in Content (sorted by semester, then priority) and can change it. A priority an admin edited is never overwritten.

### Routine-aware AI planner (student)
- **Routine questions** (Settings → My daily routine): wake-up, bath & get ready, breakfast, leave home for college, travel time, lunch, evening snacks, back home, dinner, free time and sleep, separately for college days, weekends and holidays.
  Once they are saved, sleep, meals, bath, travel, classes and free time are **fixed**: the planner never plans over them and a task cannot be dragged onto them.
- **Skills come from the student's career goal**, plus the courses and projects they took. Skills the goal needs that are not yet quiz-verified (at most three at a time) are added as `Learn <skill> (for <goal>)`; skills already covered by a course or project are not repeated.
- **The week before an internal or exam is subjects only.** From 7 days before until the test, 100% of study time goes to subjects (the subject with the test first); skills return afterwards.
- **Only skill work ever moves to another day.** If a test week or a full day pushes skill time out, it moves to the next day and the student gets an alert (in the plan preview, after saving, as an in-app notice and as a browser notification if allowed). Meals and sleep are never moved.
- Run `alembic upgrade head` (or delete the dev database) so the new routine columns (`back_home_time`, `free_time_start`, `free_time_mins`) exist.

### Daily planner (student)
Daily plan shows the full 0-24h day: sleep, meals (incl. evening snacks), classes, study tasks and free time.
- **Routine:** Settings → My daily routine (wake, bath, breakfast, lunch, snacks, dinner, sleep; separate for college days, weekends and holidays). Bedtime after midnight (00:00-03:59) is supported.
- **Tasks:** Done (next task starts from now), More time (+15/+30/+60), Tomorrow, Undo.
- **Voice or text:** "I finished DBMS", "need 30 more minutes for SQL", "move aptitude to tomorrow", "skip revision", plus "busy tomorrow 2 to 6", "Friday is a holiday", "lab got extended till 5".
- **Alarms:** ring before and at the start of tasks, classes, meals and bedtime while Lakshya is open in a browser tab or installed app (they cannot ring when the browser is closed).

### 3. Tests
```bash
pytest backend/tests -v
```


## Calendar & timetable uploads
Academic calendars and class timetables can be uploaded as PDF, Word (.docx), Excel (.xlsx/.xls), CSV, ICS (calendar only) or a photo/scan, printed or handwritten (JPG, PNG, WEBP, HEIC). Tables in Excel/Word/PDF/CSV are read exactly with no AI; photos and scans are straightened, contrast-boosted and read by the vision model (Tesseract is a printed-text backup). Every row is validated in code and shown for review before anything is saved. See `backend/app/services/doc_reader.py`, `timetable_parse.py`, `upload_pipeline.py`.

## Daily plan wheel
The Daily plan page shows the day as a 24-hour spin wheel (0/24 on the top line, one wedge per hour). Tap a task to select it, drag it to move it, or pull either white dot to stretch or shrink it. The task stays exactly where you put it (`task_items.fixed`) and every other task is pushed later or pulled earlier around it (`PUT /tasks/{id}/window`). Tap a free slice or "Add task" to put a new task at an exact time (`POST /tasks` with `start_time`/`end_time`); "Let Lakshya place it" (`PUT /tasks/{id}/unfix`) hands it back to the planner. Moves that overlap classes, travel, calendar events or busy time are refused.


## Forgot password (students and admin)

The login screen has "Forgot password?". It emails a one-time code through the same Brevo setup (same limits as registration), then lets the person set a new password.

## Email verification (OTP) on registration

Students and the admin must verify their email before an account is created. A 6-digit code is emailed through
[Brevo](https://app.brevo.com) (valid 10 min, max 5 wrong tries, 60 s resend cooldown, stored hashed).

Set these in `backend/.env` (and in your host's environment variables on Render/Vercel/etc.):

```
BREVO_API_KEY=xkeysib-...
BREVO_SENDER_EMAIL=you@yourdomain.com   # must be a verified sender in Brevo
BREVO_SENDER_NAME=Lakshya AI
ENVIRONMENT=production
```

With `ENVIRONMENT=development` and no key, the code is printed in the backend console instead of emailed.
In any other environment, a missing key makes the OTP endpoints return 503.
New table `email_otps` is created automatically (or run `alembic upgrade head`).
