"""Application settings and named planner assumptions (PDF sections A3, A7, C1)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Lakshya AI"
    environment: str = "development"
    database_url: str = ""
    jwt_secret: str = "dev-change-this-secret-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    gemini_fallback_model: str = "gemini-flash-lite-latest"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "in"
    adzuna_monthly_limit: int = 1000

    youtube_api_key: str = ""

    # Brevo (transactional email) - used to send registration OTPs
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    brevo_sender_name: str = "Lakshya AI"
    otp_expiry_minutes: int = 10
    otp_resend_seconds: int = 60
    otp_max_attempts: int = 5
    cron_secret: str = "dev-cron-secret"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Named planner assumptions (PDF A3 / A7)
    w_urgency: float = 0.40
    w_difficulty: float = 0.20
    w_weakness: float = 0.20
    w_pending: float = 0.20
    career_urgency_weight: float = 0.45

    normal_academic_pct: int = 60
    normal_career_pct: int = 40
    exam_academic_pct: int = 75
    exam_career_pct: int = 25
    drive_academic_pct: int = 50
    drive_career_pct: int = 50

    exam_shift_days: int = 10
    drive_shift_days: int = 7
    default_buffer_minutes: int = 30
    min_study_block_minutes: int = 25
    estimate_scale_min: float = 0.7
    estimate_scale_max: float = 1.8

    default_module_hours: float = 4.0
    default_skill_step_hours: float = 6.0
    default_project_milestone_hours: float = 5.0
    soft_delete_retention_days: int = 30
    ai_pdf_batch_pages: int = 8

    @property
    def effective_database_url(self) -> str:
        if self.database_url.strip():
            url = self.database_url.strip()
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg://", 1)
            elif url.startswith("postgresql://") and "+psycopg" not in url:
                url = url.replace("postgresql://", "postgresql+psycopg://", 1)
            return url
        return f"sqlite:///{(BACKEND_DIR / 'lakshya_dev.db').as_posix()}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


SKILL_LEVELS = ["Beginner", "Basic", "Intermediate", "Advanced", "Expert"]
DIFFICULTY_WEIGHTS = {"Easy": 1.0, "Medium": 2.0, "Hard": 3.0}
EVENT_TYPES = [
    "holiday",
    "submission",
    "internal test",
    "theory exam",
    "practical exam",
    "lab exam",
    "semester start or end",
    "project review",
    "fest",
    "special working day",
    "other",
]
# The only two schemes the college runs. Admin assigns one to every student batch.
SCHEMES = [
    {"name": "VTU 2022 Scheme", "kind": "VTU", "scheme_year": 2022},
    {"name": "Autonomous 2025 Scheme", "kind": "Autonomous", "scheme_year": 2025},
]


@lru_cache
def get_settings() -> Settings:
    return Settings()
