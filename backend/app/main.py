"""FastAPI application entrypoint for Lakshya AI."""
from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sys
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import inspect, text

from .api import admin, admin_manage, auth, cron, student_academic, student_career, student_history, student_opportunities, student_planning
from .api.deps import limiter
from .core.config import get_settings
from .core.database import Base, SessionLocal, engine
from .models import AICache, User


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    insp = inspect(engine)
    if "student_profiles" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("student_profiles")}
        with engine.begin() as conn:
            if "profile_completed" not in cols:
                conn.execute(text("ALTER TABLE student_profiles ADD COLUMN profile_completed BOOLEAN NOT NULL DEFAULT 0"))
            if "career_goal_ids" not in cols:
                conn.execute(text("ALTER TABLE student_profiles ADD COLUMN career_goal_ids JSON NOT NULL DEFAULT '[]'"))
    if "student_profiles" in insp.get_table_names():
        # Preferred language, tech-terms switch and target package were removed from the profile.
        cols = {c["name"] for c in insp.get_columns("student_profiles")}
        for gone in ("preferred_language", "keep_tech_terms_english", "target_package_lpa"):
            if gone in cols:
                try:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE student_profiles DROP COLUMN {gone}"))
                except Exception:
                    logging.exception("Could not drop student_profiles.%s (harmless; the column is ignored)", gone)
    if "student_roster" in insp.get_table_names():
        rcols = {c["name"] for c in insp.get_columns("student_roster")}
        if "scheme_id" not in rcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE student_roster ADD COLUMN scheme_id INTEGER REFERENCES schemes(id)"))
    if "subjects" in insp.get_table_names():
        scols = {c["name"] for c in insp.get_columns("subjects")}
        if "priority" not in scols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE subjects ADD COLUMN priority INTEGER NOT NULL DEFAULT 5"))
    if "off_campus_openings" in insp.get_table_names():
        ocols = {c["name"] for c in insp.get_columns("off_campus_openings")}
        with engine.begin() as conn:
            if "interview_date" not in ocols:
                conn.execute(text("ALTER TABLE off_campus_openings ADD COLUMN interview_date VARCHAR(20)"))
            if "skills_text" not in ocols:
                conn.execute(text("ALTER TABLE off_campus_openings ADD COLUMN skills_text JSON NOT NULL DEFAULT '[]'"))
            if "link_verified_at" not in ocols:
                conn.execute(text("ALTER TABLE off_campus_openings ADD COLUMN link_verified_at DATETIME"))
    if "daily_routine_profiles" in insp.get_table_names():
        rcols = {c["name"] for c in insp.get_columns("daily_routine_profiles")}
        with engine.begin() as conn:
            if "snacks_time" not in rcols:
                conn.execute(text("ALTER TABLE daily_routine_profiles ADD COLUMN snacks_time VARCHAR(10) NOT NULL DEFAULT '17:30'"))
            if "snacks_mins" not in rcols:
                conn.execute(text("ALTER TABLE daily_routine_profiles ADD COLUMN snacks_mins INTEGER NOT NULL DEFAULT 20"))
            if "back_home_time" not in rcols:
                conn.execute(text("ALTER TABLE daily_routine_profiles ADD COLUMN back_home_time VARCHAR(10)"))
            if "free_time_start" not in rcols:
                conn.execute(text("ALTER TABLE daily_routine_profiles ADD COLUMN free_time_start VARCHAR(10) NOT NULL DEFAULT '21:00'"))
            if "free_time_mins" not in rcols:
                conn.execute(text("ALTER TABLE daily_routine_profiles ADD COLUMN free_time_mins INTEGER NOT NULL DEFAULT 30"))
    if "drives" in insp.get_table_names():
        dcols = {c["name"] for c in insp.get_columns("drives")}
        with engine.begin() as conn:
            if "domain" not in dcols:
                conn.execute(text("ALTER TABLE drives ADD COLUMN domain VARCHAR(200) NOT NULL DEFAULT ''"))
            if "skills_text" not in dcols:
                conn.execute(text("ALTER TABLE drives ADD COLUMN skills_text JSON NOT NULL DEFAULT '[]'"))
            if "other_skills_text" not in dcols:
                conn.execute(text("ALTER TABLE drives ADD COLUMN other_skills_text JSON NOT NULL DEFAULT '[]'"))
    if "task_items" in insp.get_table_names():
        tcols = {c["name"] for c in insp.get_columns("task_items")}
        if "fixed" not in tcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE task_items ADD COLUMN fixed BOOLEAN NOT NULL DEFAULT 0"))
        if "source" not in tcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE task_items ADD COLUMN source VARCHAR(10) NOT NULL DEFAULT 'manual'"))
    if "subject_resources" in insp.get_table_names():
        rcols = {c["name"] for c in insp.get_columns("subject_resources")}
        if "url" not in rcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE subject_resources ADD COLUMN url VARCHAR(600)"))
    if "learning_targets" in insp.get_table_names():
        ltcols = {c["name"] for c in insp.get_columns("learning_targets")}
        if "deadline_time" not in ltcols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE learning_targets ADD COLUMN deadline_time VARCHAR(10)"))
    if "student_subject_states" in insp.get_table_names():
        scols = {c["name"] for c in insp.get_columns("student_subject_states")}
        if "selected_project" not in scols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE student_subject_states ADD COLUMN selected_project JSON"))
    threading.Thread(target=_startup_seed, daemon=True).start()
    yield


def _ensure_schemes_and_roster(db):
    """Keep exactly the VTU 2022 and Autonomous 2025 schemes; give roster rows without a scheme VTU 2022."""
    from .api.deps import ensure_schemes
    from .models import StudentRoster

    schemes = ensure_schemes(db)
    vtu = schemes["VTU"]
    db.query(StudentRoster).filter(StudentRoster.scheme_id.is_(None)).update({"scheme_id": vtu.id}, synchronize_session=False)
    db.commit()


def _startup_seed():
    backend_dir = str(Path(__file__).resolve().parents[1])
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    db = SessionLocal()
    try:
        from seed import ensure_roster_branches, seed_all
        seed_all(db)  # catalog content only; no demo accounts
        ensure_roster_branches(db)
        _ensure_schemes_and_roster(db)
        # Load the CSV catalog (skills, career goals, goal skills, prerequisites) so students can pick from all of it.
        # Add-only: rows that already exist (including admin edits, hidden or deleted rows) are never overwritten.
        try:
            from .services.catalog_loader import load_catalog
            load_catalog(db, update_existing=False)
        except Exception:
            db.rollback()
            logging.exception("Catalog CSV load failed (skills / career goals)")
        # Remove the three old sample companies (they were demo data, not real recruiters).
        from .models import Company as _Company, Drive as _Drive, StudentDriveRegistration as _Reg
        _sample = ["Northwind Analytics", "Kiran Soft", "Bluegrid"]
        _ids = [d.id for d in db.query(_Drive).filter(_Drive.company_name.in_(_sample)).all()]
        if _ids:
            db.query(_Reg).filter(_Reg.drive_id.in_(_ids)).delete(synchronize_session=False)
            db.query(_Drive).filter(_Drive.id.in_(_ids)).delete(synchronize_session=False)
        db.query(_Company).filter(_Company.name.in_(_sample)).delete(synchronize_session=False)
        db.commit()
        # Load the 2026 on-campus recruiter list once (skipped if any of those companies already exist, even deleted ones,
        # so admin edits and deletions are never overwritten on restart).
        from .models import Drive
        from .services.campus_recruiters_loader import DEFAULT_XLSX, load_campus_recruiters
        if DEFAULT_XLSX.exists() and not db.query(Drive).filter(Drive.company_name == "ITC Infotech").first():
            load_campus_recruiters(db)
        # Remove demo accounts left over from older databases & purge stale fallback AI cache entries.
        for email in ("ananya@lakshya.edu", "admin@lakshya.edu", "superadmin@lakshya.edu"):
            old = db.query(User).filter(User.email == email).first()
            if old:
                db.delete(old)
        db.query(AICache).filter(AICache.model_used.in_(["offline-fallback", "limit-fallback"])).delete(synchronize_session=False)
        db.commit()
        # Remove the ready-made tasks the old "Plan my week" filled the plan with (pending ones only: anything the student
        # placed on the wheel, pinned, finished or added themselves stays, and so do tasks of the AI planner).
        from sqlalchemy import or_ as _or
        from .models import TaskItem as _Task
        db.query(_Task).filter(
            _Task.status == "pending", _Task.fixed == False, _Task.pinned == False, _Task.source != "ai",  # noqa: E712
            _or(_Task.module_id.isnot(None), _Task.drive_id.isnot(None), _Task.title.like("Learn: %"), _Task.title == "Skill practice & diagnostic prep"),
        ).delete(synchronize_session=False)
        db.commit()
        # "Life event: Free time" blocks (made by the old "add free time" button) are removed for good.
        from .models import LifeEvent as _Life
        db.query(_Life).filter(_Life.title.ilike("free time%")).delete(synchronize_session=False)
        db.commit()
        from .services.roster_loader import load_roster
        load_roster(db)
        from .services.subject_cleanup import cleanup_duplicate_subjects
        cleanup_duplicate_subjects(db)
        from .services.notes_loader import load_notes_catalog
        load_notes_catalog(db)
        from .services.modules_yt_loader import load_modules_yt
        load_modules_yt(db)
        from .services.subject_policy import apply_module_free_policy
        apply_module_free_policy(db)  # labs, projects, internships and NSS/Yoga have no chapters: their files stay as additional resources
        from .services.credits_sync import sync_credits
        sync_credits(db)
        from .services.subject_policy import apply_subject_policy
        apply_subject_policy(db)  # hide subjects a branch does not offer, set study priority for all departments
    except Exception:
        logging.exception("Startup seed/roster sync failed")
    finally:
        db.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Lakshya AI API",
        version="1.0.0",
        description="Academic and Career Balance Planner for College Students",
        lifespan=lifespan,
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": settings.app_name, "environment": settings.environment}

    app.include_router(auth.router)
    app.include_router(student_academic.router)
    app.include_router(student_career.router)
    app.include_router(student_planning.router)
    app.include_router(student_opportunities.router)
    app.include_router(student_history.router)
    app.include_router(admin.router)
    app.include_router(admin_manage.router)
    app.include_router(cron.router)
    return app


app = create_app()