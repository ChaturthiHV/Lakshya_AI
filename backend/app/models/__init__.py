"""SQLAlchemy models for Lakshya AI (Student + Admin + Calendar + Timetable + AI Cache)."""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdminEntityMixin:
    status: Mapped[str] = mapped_column(String(20), default="Published", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# --- Users, Auth & Student Profile ---

class College(AdminEntityMixin, Base):
    __tablename__ = "colleges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    university_type: Mapped[str] = mapped_column(String(30), default="VTU")  # VTU | Autonomous


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    usn: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), default="student", nullable=False)  # student | college_admin | super_admin
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    pseudonym_id: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class EmailOTP(Base):
    """One-time code emailed during registration (students and admin). Only a hash of the code is stored."""

    __tablename__ = "email_otps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)  # student_register | admin_register | password_reset
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentRoster(Base):
    """College-provided list of students (from the Student Contacts sheet). Registration picks a row from here."""

    __tablename__ = "student_roster"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_year: Mapped[int] = mapped_column(Integer, nullable=False)
    semester: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    branch: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    usn: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    registered_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    consent_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    scheme_id: Mapped[int | None] = mapped_column(ForeignKey("schemes.id"), nullable=True)
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    semester: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    section: Mapped[str] = mapped_column(String(20), default="A", nullable=False)
    lab_batch: Mapped[str] = mapped_column(String(20), default="B1", nullable=False)
    elective_subject_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    preferred_language: Mapped[str] = mapped_column(String(40), default="English", nullable=False)
    keep_tech_terms_english: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    weekly_study_hours: Mapped[float] = mapped_column(Float, default=24.0, nullable=False)

    cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    backlogs: Mapped[int | None] = mapped_column(Integer, nullable=True)

    placement_mode: Mapped[str] = mapped_column(String(20), default="both", nullable=False)  # on-campus | off-campus | both
    career_goal_id: Mapped[int | None] = mapped_column(ForeignKey("career_goals.id"), nullable=True)
    career_goal_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    target_package_lpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    ics_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    profile_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="profile")


# --- Academic Structure ---

class Scheme(AdminEntityMixin, Base):
    __tablename__ = "schemes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), default="VTU", nullable=False)  # VTU | Autonomous
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    scheme_year: Mapped[int] = mapped_column(Integer, default=2022, nullable=False)


class Branch(AdminEntityMixin, Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scheme_id: Mapped[int] = mapped_column(ForeignKey("schemes.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    cycle: Mapped[str | None] = mapped_column(String(40), nullable=True)  # Physics / Chemistry for 1st year


class Subject(AdminEntityMixin, Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scheme_id: Mapped[int] = mapped_column(ForeignKey("schemes.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    semester: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    subject_type: Mapped[str] = mapped_column(String(20), default="Theory", nullable=False)  # Theory | Lab | Non-credit
    is_elective: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    exam_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Study priority 1 (low) .. 10 (high). Set by an admin only; students see it read-only.
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False, server_default="5")

    modules: Mapped[list["Module"]] = relationship(back_populates="subject", cascade="all, delete-orphan")


class Module(AdminEntityMixin, Base):
    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    module_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    estimated_hours: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)

    subject: Mapped["Subject"] = relationship(back_populates="modules")


class NoteResource(AdminEntityMixin, Base):
    __tablename__ = "note_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    drive_file_id: Mapped[str] = mapped_column(String(120), nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    diagram_note: Mapped[str] = mapped_column(String(300), default="diagrams: see the PDF", nullable=False)
    link_healthy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class YouTubeLink(AdminEntityMixin, Base):
    __tablename__ = "youtube_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    video_id: Mapped[str] = mapped_column(String(40), nullable=False)
    link_healthy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class QuestionPaper(AdminEntityMixin, Base):
    __tablename__ = "question_papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    drive_file_id: Mapped[str] = mapped_column(String(120), nullable=False)
    exam_month: Mapped[str] = mapped_column(String(30), nullable=False)
    exam_year: Mapped[int] = mapped_column(Integer, nullable=False)
    scheme_pattern: Mapped[str] = mapped_column(String(50), default="VTU_5_MOD", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)


class QuestionItem(AdminEntityMixin, Base):
    __tablename__ = "question_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("question_papers.id", ondelete="CASCADE"), nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    q_number: Mapped[str] = mapped_column(String(20), nullable=False)
    part: Mapped[str] = mapped_column(String(10), default="a", nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    topic: Mapped[str] = mapped_column(String(150), default="General", nullable=False)


class SubjectResource(AdminEntityMixin, Base):
    """Drive resources that are not module notes: question banks, papers, textbooks, lab files, folders, slides."""
    __tablename__ = "subject_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), default="notes", nullable=False)  # notes|question_bank|question_paper|textbook|lab|syllabus|resource_folder
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    link_type: Mapped[str] = mapped_column(String(12), default="file", nullable=False)  # file|folder|gdoc|gslides|ytsearch
    drive_id: Mapped[str] = mapped_column(String(120), nullable=False)  # Drive ID, or "yt:<hash>" for YouTube search links
    url: Mapped[str | None] = mapped_column(String(600), nullable=True)  # only for link_type "ytsearch"
    link_healthy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StudentSubjectState(Base):
    __tablename__ = "student_subject_states"
    __table_args__ = (UniqueConstraint("user_id", "subject_id", name="uq_student_subject"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="Medium", nullable=False)  # Easy | Medium | Hard
    internal_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    exam_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    completed_module_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    weak_topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    quiz_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    selected_project: Mapped[dict | None] = mapped_column(JSON, nullable=True)


# --- Career, Skills, Goals, Drives, Courses, Projects ---

class Skill(AdminEntityMixin, Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Technical", nullable=False)
    estimated_hours_per_level: Mapped[float] = mapped_column(Float, default=6.0, nullable=False)


class SkillPrerequisite(AdminEntityMixin, Base):
    __tablename__ = "skill_prerequisites"
    __table_args__ = (UniqueConstraint("skill_id", "prerequisite_skill_id", name="uq_skill_prereq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    prerequisite_skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)


class SubjectSkillMap(AdminEntityMixin, Base):
    __tablename__ = "subject_skill_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    suggested_level: Mapped[int] = mapped_column(Integer, default=2, nullable=False)


class CareerGoal(AdminEntityMixin, Base):
    __tablename__ = "career_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class GoalSkillReq(AdminEntityMixin, Base):
    __tablename__ = "goal_skill_reqs"
    __table_args__ = (UniqueConstraint("goal_id", "skill_id", name="uq_goal_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("career_goals.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    required_level: Mapped[int] = mapped_column(Integer, default=3, nullable=False)


class Company(AdminEntityMixin, Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    company_type: Mapped[str] = mapped_column(String(60), default="Product", nullable=False)
    website: Mapped[str] = mapped_column(String(300), default="", nullable=False)


class JDRole(AdminEntityMixin, Base):
    __tablename__ = "jd_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("career_goals.id"), nullable=True)
    skill_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Drive(AdminEntityMixin, Base):
    __tablename__ = "drives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(160), nullable=False)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("career_goals.id"), nullable=True)
    jd_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skill_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    drive_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    package_lpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_backlogs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eligible_branch_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    rounds: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    registration_link: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    domain: Mapped[str] = mapped_column(String(200), default="", nullable=False)  # industry / domain of the company
    skills_text: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # technical skills required (free text)
    other_skills_text: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # soft / other skills (free text)


class StudentDriveRegistration(Base):
    __tablename__ = "student_drive_registrations"
    __table_args__ = (UniqueConstraint("user_id", "drive_id", name="uq_student_drive"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    drive_id: Mapped[int] = mapped_column(ForeignKey("drives.id", ondelete="CASCADE"), nullable=False)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OffCampusOpening(AdminEntityMixin, Base):
    __tablename__ = "off_campus_openings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(30), default="admin", nullable=False)  # admin | adzuna
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("career_goals.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str] = mapped_column(String(160), default="India", nullable=False)
    salary_display: Mapped[str] = mapped_column(String(120), default="Not listed", nullable=False)
    url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extracted_skill_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    closing_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    interview_date: Mapped[str | None] = mapped_column(String(20), nullable=True)  # interview / walk-in / drive date, if announced
    skills_text: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # skills named in the posting
    link_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FreeOpportunity(Base):
    """AI-discovered free course / project / internship. Refreshed hourly; shown only while its link verifies."""
    __tablename__ = "free_opportunities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # course | project | internship
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    provider: Mapped[str] = mapped_column(String(160), default="", nullable=False)  # platform / company / repo owner
    url: Mapped[str] = mapped_column(String(600), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    level: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    duration: Mapped[str] = mapped_column(String(80), default="", nullable=False)  # course length / project time / internship length
    location: Mapped[str] = mapped_column(String(160), default="", nullable=False)  # internships
    stipend: Mapped[str] = mapped_column(String(120), default="", nullable=False)  # internships
    deadline: Mapped[str | None] = mapped_column(String(20), nullable=True)
    hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # estimated effort, used to plan timings
    link_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Course(AdminEntityMixin, Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    platform: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_hours: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    is_free: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    start_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    link_healthy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Project(AdminEntityMixin, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("career_goals.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skill_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="Medium", nullable=False)
    estimated_hours: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    milestones: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    semester_guideline: Mapped[str] = mapped_column(Text, default="", nullable=False)


class DiagnosticQuestion(AdminEntityMixin, Base):
    __tablename__ = "diagnostic_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    q_type: Mapped[str] = mapped_column(String(20), default="mcq", nullable=False)  # mcq | short
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    correct_answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)


class StudentSkillState(Base):
    __tablename__ = "student_skill_states"
    __table_args__ = (UniqueConstraint("user_id", "skill_id", name="uq_student_skill"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    claimed_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verified_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudentSavedJD(Base):
    __tablename__ = "student_saved_jds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="Custom JD", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    matched_skill_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    unknown_keywords: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --- Calendar, Timetable, Daily Routine, Life Events & Reschedule ---

class CalendarEvent(AdminEntityMixin, Base):
    __tablename__ = "calendar_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope: Mapped[str] = mapped_column(String(20), default="college", nullable=False)  # college | student
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    scheme_id: Mapped[int | None] = mapped_column(ForeignKey("schemes.id"), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), default="other", nullable=False)
    start_date: Mapped[str] = mapped_column(String(20), nullable=False)
    end_date: Mapped[str] = mapped_column(String(20), nullable=False)
    subject_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confidence: Mapped[str] = mapped_column(String(20), default="high", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class TimetableSlot(AdminEntityMixin, Base):
    __tablename__ = "timetable_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope: Mapped[str] = mapped_column(String(20), default="section", nullable=False)  # section | student
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(20), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)

    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 0=Mon..6=Sun
    start_time: Mapped[str] = mapped_column(String(10), nullable=False)  # HH:MM
    end_time: Mapped[str] = mapped_column(String(10), nullable=False)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    label: Mapped[str] = mapped_column(String(150), nullable=False)
    lab_batch: Mapped[str | None] = mapped_column(String(20), nullable=True)


class TimetableException(Base):
    __tablename__ = "timetable_exceptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    date_str: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # cancelled | extra | swapped
    start_time: Mapped[str] = mapped_column(String(10), nullable=False)
    end_time: Mapped[str] = mapped_column(String(10), nullable=False)
    label: Mapped[str] = mapped_column(String(150), nullable=False)


class DailyRoutineProfile(Base):
    __tablename__ = "daily_routine_profiles"
    __table_args__ = (UniqueConstraint("user_id", "profile_kind", name="uq_user_routine_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    profile_kind: Mapped[str] = mapped_column(String(20), default="college_day", nullable=False)  # college_day | holiday | weekend
    wake_time: Mapped[str] = mapped_column(String(10), default="06:30", nullable=False)
    sleep_time: Mapped[str] = mapped_column(String(10), default="22:30", nullable=False)
    bath_get_ready_start: Mapped[str] = mapped_column(String(10), default="06:40", nullable=False)
    bath_get_ready_mins: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    breakfast_time: Mapped[str] = mapped_column(String(10), default="07:15", nullable=False)
    breakfast_mins: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    leave_home_time: Mapped[str] = mapped_column(String(10), default="08:00", nullable=False)
    travel_to_mins: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    lunch_time: Mapped[str] = mapped_column(String(10), default="13:00", nullable=False)
    lunch_mins: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    travel_from_mins: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    snacks_time: Mapped[str] = mapped_column(String(10), default="17:30", nullable=False)
    snacks_mins: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    dinner_time: Mapped[str] = mapped_column(String(10), default="19:30", nullable=False)
    dinner_mins: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    back_home_time: Mapped[str | None] = mapped_column(String(10), nullable=True)  # reaches home (college days); empty = worked out from the last class
    free_time_start: Mapped[str] = mapped_column(String(10), default="21:00", nullable=False, server_default="21:00")
    free_time_mins: Mapped[int] = mapped_column(Integer, default=30, nullable=False, server_default="30")


class PerDayOverride(Base):
    __tablename__ = "per_day_overrides"
    __table_args__ = (UniqueConstraint("user_id", "date_str", name="uq_user_day_override"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    date_str: Mapped[str] = mapped_column(String(20), nullable=False)
    overrides: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class StudyPreference(Base):
    __tablename__ = "study_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    best_study_time: Mapped[str] = mapped_column(String(20), default="evening", nullable=False)  # morning | evening | night
    max_study_hours_per_day: Mapped[float] = mapped_column(Float, default=4.5, nullable=False)
    session_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    commute_revision: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    holidays_extra_study: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    minimum_plan_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LearningTarget(Base):
    __tablename__ = "learning_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)  # course | skill | project | module
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), default="finish_in_days", nullable=False)  # finish_in_days | hours_per_week | hours_per_day
    value: Mapped[float] = mapped_column(Float, default=14.0, nullable=False)
    total_hours_needed: Mapped[float] = mapped_column(Float, default=12.0, nullable=False)
    hard_deadline: Mapped[str | None] = mapped_column(String(20), nullable=True)
    deadline_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    priority_rank: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class TaskItem(Base):
    __tablename__ = "task_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="academic", nullable=False)  # academic | career
    scheduled_date: Mapped[str] = mapped_column(String(20), nullable=False)
    start_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    end_time: Mapped[str | None] = mapped_column(String(10), nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    actual_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending | done | partial | missed | skipped
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fixed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # student placed it at start_time-end_time on the wheel; the rest flows around it
    source: Mapped[str] = mapped_column(String(10), default="manual", nullable=False, server_default="manual")  # manual (student's own) | ai (made by the AI planner; a re-plan may replace it)
    priority_score: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    hard_deadline: Mapped[str | None] = mapped_column(String(20), nullable=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), nullable=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    drive_id: Mapped[int | None] = mapped_column(ForeignKey("drives.id"), nullable=True)


class LifeEvent(Base):
    __tablename__ = "life_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="function", nullable=False)  # function | trip | unwell | extra_class | custom
    start_date: Mapped[str] = mapped_column(String(20), nullable=False)
    end_date: Mapped[str] = mapped_column(String(20), nullable=False)
    start_time: Mapped[str] = mapped_column(String(10), default="10:00", nullable=False)
    end_time: Mapped[str] = mapped_column(String(10), default="18:00", nullable=False)


class RescheduleLog(Base):
    __tablename__ = "reschedule_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_before: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    snapshot_after: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    undone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --- AI Cache, Audit History, Reports, Notices, Bookmarks ---

class AICache(Base):
    __tablename__ = "ai_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    feature: Mapped[str] = mapped_column(String(60), nullable=False)
    language: Mapped[str] = mapped_column(String(40), default="English", nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    model_used: Mapped[str] = mapped_column(String(80), default="gemini", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EditHistory(Base):
    __tablename__ = "edit_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    table_name: Mapped[str] = mapped_column(String(60), nullable=False)
    record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)  # create | edit | hide | show | delete | restore | publish
    actor_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    old_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    undone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentReport(Base):
    __tablename__ = "student_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)  # ai_answer | translation | note | youtube | quiz | opening
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    details: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)  # open | resolved
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InAppNotice(Base):
    __tablename__ = "in_app_notices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="info", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    item_type: Mapped[str] = mapped_column(String(30), nullable=False)  # subject | note | question
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class JobFeedSettings(Base):
    __tablename__ = "job_feed_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goals: Mapped[list] = mapped_column(JSON, default=lambda: ["Data Analyst", "Web Developer"], nullable=False)
    keywords: Mapped[list] = mapped_column(JSON, default=lambda: ["fresher", "intern", "graduate"], nullable=False)
    cities: Mapped[list] = mapped_column(JSON, default=lambda: ["Bengaluru", "Remote"], nullable=False)
    calls_used_this_month: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    month_key: Mapped[str] = mapped_column(String(10), default="2026-11", nullable=False)
    last_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIInteractionHistory(Base):
    """Stores student-visible history of AI explanations, doubts, flashcards, translations, copilot, and recommendations."""
    __tablename__ = "ai_interaction_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    feature: Mapped[str] = mapped_column(String(40), index=True, nullable=False)  # explain | doubt_chat | flashcards | translate | copilot | courses | projects
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    response_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    response_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    ai_used: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class QuizAttempt(Base):
    """Stores chapter (30-Q) and skill diagnostic (up to 30-Q) quiz sessions, answers, scores, and Beginner/Intermediate/Advanced ranks."""
    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    quiz_type: Mapped[str] = mapped_column(String(30), index=True, nullable=False)  # chapter_quiz | skill_diagnostic
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(120), default="AI Generated", nullable=False)
    questions_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    answers_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    details_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accuracy_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    assigned_tier: Mapped[str | None] = mapped_column(String(30), nullable=True)  # Beginner | Intermediate | Advanced
    tier_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    weak_topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="in_progress", nullable=False)  # in_progress | completed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StarredItem(Base):
    """A student's starred doubt, quiz question or flashcard.

    The content is copied into ``payload`` so a starred item survives deleting the
    chat/quiz history it came from.
    """
    __tablename__ = "starred_items"
    __table_args__ = (UniqueConstraint("user_id", "ref_key", name="uq_starred_user_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    item_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # doubt | quiz_question | flashcard
    ref_key: Mapped[str] = mapped_column(String(300), nullable=False)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
