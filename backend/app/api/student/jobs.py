"""POST /jobs/daily: called by GitHub Actions every morning (daily_job.yml). Not a student endpoint."""
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.services.planning import daily_job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/daily")
def daily(x_job_secret: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not settings.job_secret or not x_job_secret or not hmac.compare_digest(x_job_secret, settings.job_secret):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")
    return daily_job_service.run_daily(db)
