"""Idempotent seed script for Lakshya AI (admin accounts + full VTU CSE Sem 4 demo dataset)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine
from app.core.security import generate_pseudonym_id, hash_password
from app.models import (
    Branch,
    CalendarEvent,
    CareerGoal,
    College,
    Company,
    Course,
    DailyRoutineProfile,
    DiagnosticQuestion,
    Drive,
    GoalSkillReq,
    InAppNotice,
    JobFeedSettings,
    LearningTarget,
    Module,
    NoteResource,
    OffCampusOpening,
    Project,
    QuestionItem,
    QuestionPaper,
    Scheme,
    Skill,
    SkillPrerequisite,
    StudentProfile,
    StudentReport,
    StudentSkillState,
    StudentSubjectState,
    StudyPreference,
    Subject,
    SubjectSkillMap,
    TaskItem,
    TimetableSlot,
    User,
    YouTubeLink,
)
from app.services.scheduler import today_ist


ROSTER_BRANCHES = [
    ("CSE", "Computer Science & Engineering"),
    ("ISE", "Information Science & Engineering"),
    ("AIML", "Artificial Intelligence & Machine Learning"),
    ("CSBS", "Computer Science & Business Systems"),
    ("CSD", "Computer Science & Design"),
    ("ECE", "Electronics & Communication Engineering"),
]


def ensure_roster_branches(db: Session) -> dict[str, Branch]:
    """Ensure all 6 college roster branches exist under the primary VTU scheme (idempotent)."""
    scheme = (
        db.query(Scheme).filter(Scheme.kind == "VTU", Scheme.is_deleted == False).first()
        or db.query(Scheme).filter(Scheme.is_deleted == False).first()
    )
    if not scheme:
        return {}
    existing = {
        b.code: b
        for b in db.query(Branch).filter(Branch.scheme_id == scheme.id, Branch.is_deleted == False).all()
    }
    created = False
    for code, name in ROSTER_BRANCHES:
        if code not in existing:
            b = Branch(scheme_id=scheme.id, code=code, name=name)
            db.add(b)
            existing[code] = b
            created = True
    if created:
        db.commit()
        for b in existing.values():
            db.refresh(b)
    return existing


def seed_all(db: Session | None = None, demo_users: bool = False) -> None:
    own_session = db is None
    if db is None:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()

    try:
        if db.query(College).first():
            ensure_roster_branches(db)
            return

        today = today_ist()
        d_plus = lambda n: (today + timedelta(days=n)).isoformat()

        # 1. Colleges, Schemes, Branches
        c1 = College(name="RV Institute of Technology", code="RVIT", university_type="VTU")
        c2 = College(name="Autonomous Engineering College", code="AEC", university_type="Autonomous")
        db.add_all([c1, c2])
        db.flush()

        s_vtu = Scheme(name="VTU 2022 Scheme", kind="VTU", scheme_year=2022)
        s_auto = Scheme(name="Autonomous 2023 Scheme", kind="Autonomous", college_id=c2.id, scheme_year=2023)
        db.add_all([s_vtu, s_auto])
        db.flush()

        b_cse = Branch(scheme_id=s_vtu.id, code="CSE", name="Computer Science & Engineering")
        b_ise = Branch(scheme_id=s_vtu.id, code="ISE", name="Information Science & Engineering")
        b_aiml = Branch(scheme_id=s_vtu.id, code="AIML", name="Artificial Intelligence & Machine Learning")
        b_csbs = Branch(scheme_id=s_vtu.id, code="CSBS", name="Computer Science & Business Systems")
        b_csd = Branch(scheme_id=s_vtu.id, code="CSD", name="Computer Science & Design")
        b_ece = Branch(scheme_id=s_vtu.id, code="ECE", name="Electronics & Communication Engineering")
        b_auto = Branch(scheme_id=s_auto.id, code="CSE", name="Computer Science (Autonomous)")
        db.add_all([b_cse, b_ise, b_aiml, b_csbs, b_csd, b_ece, b_auto])
        db.flush()

        # 2. Skills, Prerequisites & Goals
        sk_sql = Skill(name="SQL", category="Data", estimated_hours_per_level=6)
        sk_excel = Skill(name="Excel", category="Data", estimated_hours_per_level=4)
        sk_py = Skill(name="Python", category="Programming", estimated_hours_per_level=8)
        sk_stats = Skill(name="Statistics", category="Data", estimated_hours_per_level=6)
        sk_pbi = Skill(name="Power BI", category="BI", estimated_hours_per_level=5)
        sk_git = Skill(name="Git", category="Tools", estimated_hours_per_level=3)
        sk_react = Skill(name="React", category="Frontend", estimated_hours_per_level=8)
        db.add_all([sk_sql, sk_excel, sk_py, sk_stats, sk_pbi, sk_git, sk_react])
        db.flush()

        db.add_all([
            SkillPrerequisite(skill_id=sk_pbi.id, prerequisite_skill_id=sk_sql.id),
            SkillPrerequisite(skill_id=sk_pbi.id, prerequisite_skill_id=sk_excel.id),
            SkillPrerequisite(skill_id=sk_react.id, prerequisite_skill_id=sk_git.id),
        ])

        g_da = CareerGoal(name="Data Analyst", description="Analyze datasets, write SQL queries, and build BI dashboards.")
        g_wd = CareerGoal(name="Web Developer", description="Build full-stack web apps with React, APIs, and SQL.")
        db.add_all([g_da, g_wd])
        db.flush()

        db.add_all([
            GoalSkillReq(goal_id=g_da.id, skill_id=sk_sql.id, required_level=3),
            GoalSkillReq(goal_id=g_da.id, skill_id=sk_excel.id, required_level=3),
            GoalSkillReq(goal_id=g_da.id, skill_id=sk_py.id, required_level=2),
            GoalSkillReq(goal_id=g_da.id, skill_id=sk_stats.id, required_level=2),
            GoalSkillReq(goal_id=g_da.id, skill_id=sk_pbi.id, required_level=2),
            GoalSkillReq(goal_id=g_wd.id, skill_id=sk_react.id, required_level=3),
            GoalSkillReq(goal_id=g_wd.id, skill_id=sk_sql.id, required_level=2),
            GoalSkillReq(goal_id=g_wd.id, skill_id=sk_git.id, required_level=2),
        ])

        # 3. Demo accounts - only when demo_users=True (tests). Real app has none.
        student = None
        if demo_users:
            super_admin = User(
                email="superadmin@lakshya.edu",
                name="Super Admin",
                password_hash=hash_password("Admin@123"),
                role="super_admin",
                pseudonym_id=generate_pseudonym_id("superadmin"),
            )
            college_admin = User(
                email="admin@lakshya.edu",
                name="RVIT Placement & Dept Admin",
                password_hash=hash_password("Admin@123"),
                role="college_admin",
                college_id=c1.id,
                pseudonym_id=generate_pseudonym_id("collegeadmin"),
            )
            student = User(
                email="ananya@lakshya.edu",
                name="Ananya Sharma",
                password_hash=hash_password("Student@123"),
                role="student",
                college_id=c1.id,
                pseudonym_id=generate_pseudonym_id("ananya"),
            )
            db.add_all([super_admin, college_admin, student])
            db.flush()

            db.add(
                StudentProfile(
                    user_id=student.id,
                    consent_accepted=True,
                    consent_at=datetime.now(timezone.utc),
                    ai_enabled=True,
                    college_id=c1.id,
                    scheme_id=s_vtu.id,
                    branch_id=b_cse.id,
                    semester=4,
                    section="A",
                    lab_batch="B1",
                    preferred_language="Kannada",
                    weekly_study_hours=24,
                    cgpa=8.1,
                    backlogs=0,
                    placement_mode="both",
                    career_goal_id=g_da.id,
                    target_package_lpa=6.0,
                    ics_token=secrets.token_urlsafe(24),
                )
            )
            db.add(DailyRoutineProfile(user_id=student.id, profile_kind="college_day"))
            db.add(DailyRoutineProfile(user_id=student.id, profile_kind="weekend", travel_to_mins=0, travel_from_mins=0))
            db.add(StudyPreference(user_id=student.id))

        # 4. Subjects, Modules, Notes, YouTube, Question Papers
        sub_dbms = Subject(
            scheme_id=s_vtu.id, branch_id=b_cse.id, semester=4, code="BCS403",
            name="Database Management Systems", credits=4,
            description="ER modelling, relational algebra, SQL, normalization, and transactions.",
            exam_date=d_plus(17), status="Published",
        )
        sub_os = Subject(
            scheme_id=s_vtu.id, branch_id=b_cse.id, semester=4, code="BCS401",
            name="Operating Systems", credits=4,
            description="Processes, scheduling, deadlocks, memory management, and file systems.",
            exam_date=d_plus(22), status="Published",
        )
        sub_m4 = Subject(
            scheme_id=s_vtu.id, branch_id=b_cse.id, semester=4, code="BCS402",
            name="Analysis & Design of Algorithms", credits=4,
            description="Asymptotic analysis, divide and conquer, greedy, DP, and backtracking.",
            exam_date=d_plus(26), status="Published",
        )
        sub_se = Subject(
            scheme_id=s_vtu.id, branch_id=b_cse.id, semester=4, code="BCS405",
            name="Software Engineering", credits=3,
            description="SDLC models, agile, requirements, architecture, and testing.",
            exam_date=d_plus(30), status="Published",
        )
        db.add_all([sub_dbms, sub_os, sub_m4, sub_se])
        db.flush()

        db.add(SubjectSkillMap(subject_id=sub_dbms.id, skill_id=sk_sql.id, suggested_level=2))
        db.add(SubjectSkillMap(subject_id=sub_se.id, skill_id=sk_git.id, suggested_level=2))

        dbms_mods = [
            Module(subject_id=sub_dbms.id, module_number=1, title="Introduction & ER Modelling", topics=["DBMS Architecture", "ER Diagrams", "Keys"]),
            Module(subject_id=sub_dbms.id, module_number=2, title="Relational Model & Algebra", topics=["Selection", "Projection", "Joins"]),
            Module(subject_id=sub_dbms.id, module_number=3, title="SQL & Normalisation", topics=["SQL Joins", "1NF/2NF/3NF", "BCNF"]),
            Module(subject_id=sub_dbms.id, module_number=4, title="Transaction Processing", topics=["ACID", "Serializability", "Two-Phase Locking"]),
            Module(subject_id=sub_dbms.id, module_number=5, title="Indexing & NoSQL Basics", topics=["B+ Trees", "Hashing", "Document Stores"]),
        ]
        os_mods = [
            Module(subject_id=sub_os.id, module_number=1, title="OS Overview & Processes", topics=["System Calls", "PCB", "IPC"]),
            Module(subject_id=sub_os.id, module_number=2, title="CPU Scheduling & Sync", topics=["Round Robin", "Semaphores", "Mutex"]),
            Module(subject_id=sub_os.id, module_number=3, title="Deadlocks", topics=["Banker's Algorithm", "Resource Allocation Graph"]),
            Module(subject_id=sub_os.id, module_number=4, title="Memory Management", topics=["Paging", "Segmentation", "Virtual Memory"]),
            Module(subject_id=sub_os.id, module_number=5, title="File Systems & Disk Scheduling", topics=["Inodes", "SCAN/CSCAN"]),
        ]
        m4_mods = [
            Module(subject_id=sub_m4.id, module_number=1, title="Asymptotic Analysis", topics=["Big-O", "Recurrence Relations"]),
            Module(subject_id=sub_m4.id, module_number=2, title="Divide and Conquer", topics=["Merge Sort", "Quick Sort"]),
            Module(subject_id=sub_m4.id, module_number=3, title="Greedy Method", topics=["Kruskal", "Dijkstra"]),
            Module(subject_id=sub_m4.id, module_number=4, title="Dynamic Programming", topics=["Knapsack", "Floyd-Warshall"]),
            Module(subject_id=sub_m4.id, module_number=5, title="Backtracking & NP-Completeness", topics=["N-Queens", "P vs NP"]),
        ]
        se_mods = [
            Module(subject_id=sub_se.id, module_number=1, title="Process Models & Agile", topics=["Waterfall", "Scrum"]),
            Module(subject_id=sub_se.id, module_number=2, title="Requirements Engineering", topics=["SRS", "Use Cases"]),
            Module(subject_id=sub_se.id, module_number=3, title="Software Design & UML", topics=["Class Diagrams", "Cohesion & Coupling"]),
            Module(subject_id=sub_se.id, module_number=4, title="Testing & Verification", topics=["Unit Testing", "Black-Box Testing"]),
        ]
        db.add_all(dbms_mods + os_mods + m4_mods + se_mods)
        db.flush()

        # Notes & YouTube (sample public Drive IDs & YouTube educational videos)
        db.add_all([
            NoteResource(
                subject_id=sub_dbms.id,
                module_id=dbms_mods[2].id,
                title="Module 3: SQL Joins & Normalisation Notes",
                drive_file_id="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs",
                extracted_text=(
                    "Normalisation eliminates data redundancy and update anomalies by decomposing relations into well-structured tables. "
                    "1NF requires atomic attributes. 2NF removes partial functional dependency of non-prime attributes on candidate keys. "
                    "3NF removes transitive dependency. BCNF requires every determinant to be a superkey. "
                    "SQL INNER JOIN returns matching rows from both tables; LEFT JOIN returns all rows from the left table and matched rows from the right."
                ),
            ),
            NoteResource(
                subject_id=sub_os.id,
                module_id=os_mods[1].id,
                title="Module 2: CPU Scheduling & Semaphores",
                drive_file_id="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs",
                extracted_text=(
                    "CPU scheduling maximizes utilization. FCFS is non-preemptive; SJF minimizes average waiting time; Round Robin uses a fixed time quantum. "
                    "A semaphore is an integer synchronization variable accessed via wait() and signal() atomic operations to solve the critical section problem."
                ),
            ),
            YouTubeLink(
                subject_id=sub_dbms.id,
                module_id=dbms_mods[2].id,
                title="Database Normalisation (1NF, 2NF, 3NF, BCNF) Explained",
                url="https://www.youtube.com/watch?v=GFQaEYEc8_8",
                video_id="GFQaEYEc8_8",
            ),
            YouTubeLink(
                subject_id=sub_os.id,
                module_id=os_mods[1].id,
                title="CPU Scheduling Algorithms Overview",
                url="https://www.youtube.com/watch?v=EWkQl0n0w5M",
                video_id="EWkQl0n0w5M",
            ),
        ])

        qp1 = QuestionPaper(
            subject_id=sub_dbms.id, title="VTU BCS403 Dec 2024",
            drive_file_id="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs",
            exam_month="Dec", exam_year=2024, status="Published",
        )
        qp2 = QuestionPaper(
            subject_id=sub_dbms.id, title="VTU BCS403 Jul 2024",
            drive_file_id="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs",
            exam_month="Jul", exam_year=2024, status="Published",
        )
        db.add_all([qp1, qp2])
        db.flush()

        db.add_all([
            QuestionItem(paper_id=qp1.id, subject_id=sub_dbms.id, module_id=dbms_mods[2].id, q_number="5", part="a", text="Explain 1NF, 2NF and 3NF with an example relation.", marks=10, topic="Normalisation", status="Published"),
            QuestionItem(paper_id=qp2.id, subject_id=sub_dbms.id, module_id=dbms_mods[2].id, q_number="5", part="b", text="Explain 1NF, 2NF and 3NF with suitable examples.", marks=10, topic="Normalisation", status="Published"),
            QuestionItem(paper_id=qp1.id, subject_id=sub_dbms.id, module_id=dbms_mods[2].id, q_number="6", part="a", text="Differentiate between INNER JOIN and LEFT OUTER JOIN in SQL.", marks=8, topic="SQL Joins", status="Published"),
            QuestionItem(paper_id=qp1.id, subject_id=sub_dbms.id, module_id=dbms_mods[3].id, q_number="7", part="a", text="State and explain ACID properties of a transaction.", marks=8, topic="Transactions", status="Published"),
        ])

        # Student Subject States
        if demo_users:
            db.add_all([
                StudentSubjectState(user_id=student.id, subject_id=sub_dbms.id, difficulty="Hard", internal_marks=62, exam_date=d_plus(17), completed_module_ids=[dbms_mods[0].id, dbms_mods[1].id], weak_topics=["BCNF"]),
                StudentSubjectState(user_id=student.id, subject_id=sub_os.id, difficulty="Medium", internal_marks=74, exam_date=d_plus(22), completed_module_ids=[os_mods[0].id]),
                StudentSubjectState(user_id=student.id, subject_id=sub_m4.id, difficulty="Hard", internal_marks=58, exam_date=d_plus(26), completed_module_ids=[]),
                StudentSubjectState(user_id=student.id, subject_id=sub_se.id, difficulty="Easy", internal_marks=88, exam_date=d_plus(30), completed_module_ids=[se_mods[0].id, se_mods[1].id, se_mods[2].id]),
            ])

        # 5. Student Skill States & Diagnostic Quiz Questions
        if demo_users:
            db.add_all([
                StudentSkillState(user_id=student.id, skill_id=sk_sql.id, claimed_level=1, verified_level=2),
                StudentSkillState(user_id=student.id, skill_id=sk_excel.id, claimed_level=3, verified_level=3),
                StudentSkillState(user_id=student.id, skill_id=sk_py.id, claimed_level=3, verified_level=1),
                StudentSkillState(user_id=student.id, skill_id=sk_stats.id, claimed_level=1, verified_level=1),
                StudentSkillState(user_id=student.id, skill_id=sk_pbi.id, claimed_level=1, verified_level=None),
            ])

        db.add_all([
            DiagnosticQuestion(skill_id=sk_sql.id, level=2, q_type="mcq", prompt="Which SQL join returns all rows from the left table and matching rows from the right table?", options=["INNER JOIN", "LEFT JOIN", "CROSS JOIN"], correct_answer="LEFT JOIN", explanation="LEFT JOIN preserves unmatched left rows with NULLs on the right.", status="Published"),
            DiagnosticQuestion(skill_id=sk_sql.id, level=3, q_type="mcq", prompt="Which clause filters grouped aggregate results in SQL?", options=["WHERE", "HAVING", "ORDER BY"], correct_answer="HAVING", explanation="HAVING filters groups after GROUP BY.", status="Published"),
            DiagnosticQuestion(skill_id=sk_sql.id, level=3, q_type="short", prompt="Why is an index useful on a large orders table, and what is one trade-off?", options=[], correct_answer="Indexes speed up SELECT lookups and joins using B+ trees, at the cost of extra storage and slower INSERT/UPDATE writes.", status="Published"),
            DiagnosticQuestion(skill_id=sk_py.id, level=2, q_type="mcq", prompt="Which Python data structure guarantees unique elements with O(1) average lookup?", options=["list", "set", "tuple"], correct_answer="set", status="Published"),
            DiagnosticQuestion(skill_id=sk_pbi.id, level=1, q_type="mcq", prompt="In Power BI, what language is used for calculated columns and measures?", options=["DAX", "CSS", "Bash"], correct_answer="DAX", status="Draft"),
        ])

        # 6. Companies, Drives, Openings, Courses, Projects
        comp1 = Company(name="Northwind Analytics", company_type="Analytics", website="https://northwind.example.com")
        comp2 = Company(name="Kiran Soft", company_type="Product", website="https://kiransoft.example.com")
        comp3 = Company(name="Bluegrid", company_type="Services", website="https://bluegrid.example.com")
        db.add_all([comp1, comp2, comp3])
        db.flush()

        db.add_all([
            Drive(
                college_id=c1.id, company_id=comp1.id, company_name="Northwind Analytics",
                role="Data Analyst", goal_id=g_da.id,
                jd_text="Hiring fresher Data Analysts skilled in SQL, Excel, Python, Statistics and Power BI.",
                skill_ids=[sk_sql.id, sk_excel.id, sk_py.id, sk_stats.id, sk_pbi.id],
                drive_date=d_plus(18), package_lpa=6.0, min_cgpa=7.0, max_backlogs=0,
                rounds=["Online SQL & Aptitude Test", "Technical Case Study", "HR Round"],
                registration_link="https://placements.example.edu/northwind", status="Published",
            ),
            Drive(
                college_id=c1.id, company_id=comp2.id, company_name="Kiran Soft",
                role="Web Developer", goal_id=g_wd.id,
                jd_text="Full-stack graduate engineer with React, Git, and SQL skills.",
                skill_ids=[sk_react.id, sk_git.id, sk_sql.id],
                drive_date=d_plus(23), package_lpa=4.5, min_cgpa=6.5, max_backlogs=1,
                rounds=["Coding Round", "Technical Interview"],
                registration_link="https://placements.example.edu/kiransoft", status="Published",
            ),
            Drive(
                college_id=c1.id, company_id=comp3.id, company_name="Bluegrid",
                role="QA & Data Associate", goal_id=g_da.id,
                jd_text="SQL testing, Excel reporting, Python scripting.",
                skill_ids=[sk_sql.id, sk_excel.id, sk_py.id],
                drive_date=d_plus(35), package_lpa=None, min_cgpa=7.5, max_backlogs=0,
                rounds=["Aptitude", "Interview"], status="Published",
            ),
        ])

        db.add_all([
            OffCampusOpening(source="admin", title="Junior Data Analyst", company="Orbit Labs", location="Bengaluru", salary_display="Not listed", url="https://jobs.example.com/orbit", description="SQL, Excel, and Power BI dashboards for retail analytics.", extracted_skill_ids=[sk_sql.id, sk_excel.id, sk_pbi.id]),
            OffCampusOpening(source="admin", title="Business Analyst Intern", company="Mangala Tech", location="Mangaluru", salary_display="₹20k/month", url="https://jobs.example.com/mangala", description="Python data cleaning, SQL queries, and Statistics.", extracted_skill_ids=[sk_sql.id, sk_py.id, sk_stats.id]),
        ])

        db.add_all([
            Course(skill_id=sk_sql.id, title="SQL for Data Analysis (Full Free Course)", platform="Mode Analytics / YouTube", url="https://www.youtube.com/watch?v=HXV3zeQKqGY", level=2, duration_hours=8.0, is_free=True, link_healthy=True),
            Course(skill_id=sk_pbi.id, title="Power BI Dashboards from Scratch", platform="Microsoft Learn", url="https://learn.microsoft.com/en-us/training/powerplatform/power-bi", level=1, duration_hours=10.0, is_free=True, link_healthy=True),
            Course(skill_id=sk_py.id, title="Python for Data Science", platform="Kaggle Learn", url="https://www.kaggle.com/learn/python", level=2, duration_hours=6.0, is_free=True, link_healthy=True),
            Course(skill_id=sk_stats.id, title="Practical Statistics for Analysts", platform="Khan Academy", url="https://www.khanacademy.org/math/statistics-probability", level=1, duration_hours=9.0, is_free=True, link_healthy=True),
            Course(skill_id=sk_excel.id, title="Excel Pivot Tables & Lookups", platform="freeCodeCamp", url="https://www.youtube.com/watch?v=Vl0H-qTclOg", level=2, duration_hours=5.0, is_free=True, start_date=d_plus(10), link_healthy=True),
        ])

        db.add_all([
            Project(
                goal_id=g_da.id, title="Campus Placement Readiness Analyzer",
                description="Analyze anonymized student skill gaps and company drive cutoffs using SQL and Power BI.",
                skill_ids=[sk_sql.id, sk_pbi.id, sk_excel.id], difficulty="Medium", estimated_hours=18.0,
                milestones=["Design normalized PostgreSQL schema & load CSV data", "Write SQL KPI queries (eligibility & gap rates)", "Build interactive Power BI dashboard & README"],
                semester_guideline="Aligns with DBMS Mini-Project (BCS403)",
            ),
            Project(
                goal_id=g_wd.id, title="Student Study Tracker API & UI",
                description="Build a React + FastAPI tracker with Git branching and SQL persistence.",
                skill_ids=[sk_react.id, sk_sql.id, sk_git.id], difficulty="Medium", estimated_hours=22.0,
                milestones=["Create database schema & REST endpoints", "Build React dashboard components", "Write unit tests & deploy"],
                semester_guideline="Suitable for 4th semester Web / Software Engg mini-project",
            ),
        ])

        # 7. College Calendar & Section Timetable (demo/test fixtures only; real app starts clean)
        if demo_users:
            db.add_all([
                CalendarEvent(scope="college", college_id=c1.id, scheme_id=s_vtu.id, semester=4, title="Internal Assessment 1: DBMS", event_type="internal test", start_date=d_plus(4), end_date=d_plus(4), subject_code="BCS403"),
                CalendarEvent(scope="college", college_id=c1.id, scheme_id=s_vtu.id, semester=4, title="College Holiday", event_type="holiday", start_date=d_plus(8), end_date=d_plus(8)),
                CalendarEvent(scope="college", college_id=c1.id, scheme_id=s_vtu.id, semester=4, title="DBMS Lab Record Submission", event_type="submission", start_date=d_plus(11), end_date=d_plus(11), subject_code="BCS403"),
                CalendarEvent(scope="college", college_id=c1.id, scheme_id=s_vtu.id, semester=4, title="Semester Theory Exam Window", event_type="theory exam", start_date=d_plus(16), end_date=d_plus(28)),
            ])

            for dow in range(0, 5):
                db.add_all([
                    TimetableSlot(scope="section", college_id=c1.id, branch_id=b_cse.id, semester=4, section="A", day_of_week=dow, start_time="09:00", end_time="11:00", subject_id=sub_dbms.id, label="DBMS & OS Lectures"),
                    TimetableSlot(scope="section", college_id=c1.id, branch_id=b_cse.id, semester=4, section="A", day_of_week=dow, start_time="11:15", end_time="13:00", subject_id=sub_m4.id, label="Algorithms & SE"),
                    TimetableSlot(scope="section", college_id=c1.id, branch_id=b_cse.id, semester=4, section="A", day_of_week=dow, start_time="13:45", end_time="16:00", subject_id=sub_dbms.id, label="DBMS (LAB) B1", lab_batch="B1"),
                ])

        today_iso = today.isoformat()
        # 8. Today's Tasks & Learning Target
        if demo_users:
            db.add_all([
                TaskItem(user_id=student.id, title="DBMS Module 3: normalisation", kind="academic", scheduled_date=today_iso, duration_minutes=75, priority_score=8.6, hard_deadline=d_plus(17), subject_id=sub_dbms.id, module_id=dbms_mods[2].id),
                TaskItem(user_id=student.id, title="SQL practice: joins (Data Analyst gap)", kind="career", scheduled_date=today_iso, duration_minutes=60, priority_score=7.8, hard_deadline=d_plus(18)),
                TaskItem(user_id=student.id, title="OS Module 2 quiz", kind="academic", scheduled_date=today_iso, duration_minutes=30, priority_score=6.9, hard_deadline=d_plus(22), subject_id=sub_os.id, module_id=os_mods[1].id),
                TaskItem(user_id=student.id, title="Course: Power BI dashboards, week 1", kind="career", scheduled_date=d_plus(1), duration_minutes=45, priority_score=6.2),
            ])

            db.add(LearningTarget(user_id=student.id, target_type="skill", ref_id=sk_sql.id, title="SQL joins & subqueries", mode="finish_in_days", value=14, total_hours_needed=24.0, hard_deadline=d_plus(18)))

            db.add_all([
                StudentReport(user_id=student.id, target_type="translation", target_id=1, summary="Kannada translation phrasing on Module 2", details="Technical term 'semaphore' was partially translated.", status="open"),
                StudentReport(user_id=student.id, target_type="note", target_id=2, summary="Verify OS Module 4 Drive sharing", details="Check if Anyone with the link is active.", status="open"),
            ])

        # 9. Notices & Job Feed Settings
        if demo_users:
            db.add(InAppNotice(college_id=c1.id, title="College calendar loaded for Sem 4", message="4 semester events synced automatically.", kind="calendar_update"))
        db.add(JobFeedSettings())

        db.commit()
    finally:
        if own_session:
            db.close()


if __name__ == "__main__":
    seed_all()
    print("Seed completed successfully.")

    # Load the starter catalog from data/csv (all branches' skills, career goals, goal skills, prerequisites).
    from app.services.catalog_loader import load_catalog

    _db = SessionLocal()
    try:
        for _table, _counts in load_catalog(_db).items():
            print(f"catalog {_table:14s} {_counts}")
    finally:
        _db.close()
