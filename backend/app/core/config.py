"""Settings read from environment variables (or a .env file)."""
import secrets
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"  # dev | prod
    timezone: str = "Asia/Kolkata"  # "today" for plans and the daily job is the student's local day
    database_url: str = "sqlite:///./dev.db"
    migration_database_url: str = ""  # Neon direct (non-pooled) URL for Alembic, optional
    auto_create_tables: bool = False  # dev convenience only; production uses Alembic

    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 480

    cors_origins: str = "http://localhost:5173"
    trust_proxy: bool = False  # true on Render so the rate limiter sees the real client IP

    login_max_attempts: int = 5  # failed logins per email per window
    login_ip_max_attempts: int = 30  # failed logins per IP per window (shared college networks)
    login_window_seconds: int = 900
    register_max_per_hour: int = 10  # sign-up attempts per IP

    consent_file: Path = REPO_ROOT / "data" / "consent" / "consent_text.md"
    data_dir: Path = REPO_ROOT / "data"

    # Gemini (optional). The model name lives here, never in code: pick one that lists a free tier in AI Studio.
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_timeout_seconds: float = 25.0

    # Shared secret for POST /jobs/daily (GitHub Actions sends it in the X-Job-Secret header).
    job_secret: str = ""

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        url = self.database_url
        # Neon and Render hand out plain postgres:// URLs; SQLAlchemy needs the psycopg driver name.
        for old in ("postgres://", "postgresql://"):
            if url.startswith(old):
                url = "postgresql+psycopg://" + url[len(old):]
        self.database_url = url

        if not self.jwt_secret:
            if self.app_env != "dev":
                raise ValueError("JWT_SECRET must be set when APP_ENV is not 'dev'")
            # Dev only: a random secret per process. Tokens stop working when the server restarts.
            self.jwt_secret = secrets.token_urlsafe(48)
        if self.app_env != "dev" and len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def today_local() -> date:
    """Today's date in the configured timezone (Render runs in UTC, students are in India)."""
    return datetime.now(ZoneInfo(settings.timezone)).date()
