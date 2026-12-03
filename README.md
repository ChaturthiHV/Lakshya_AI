# Lakshya AI — Academic and Career Balance Planner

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

### On-campus companies (admin)
Admin → Career → Drives: add, edit, hide or delete a company with **company name, domain, job role(s), job description, technical skills and other skills**. The same details show on the Admin Overview (companies table) and on the student's *On-campus drives* tab.
To bulk-load the 2026 recruiter list from the spreadsheet (safe to re-run, it updates instead of duplicating):
```bash
cd backend
python -m app.services.campus_recruiters_loader            # uses data/Campus_Recruiters_2026.xlsx
```

### 3. Tests
```bash
pytest backend/tests -v
```
