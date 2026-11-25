import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.services.planning import calendar_service, timetable_extractor

router = APIRouter(prefix="/calendar", tags=["calendar"])


class BusyIn(BaseModel):
    date: date
    hour: int = Field(ge=0, le=23)
    reason: str = ""


class MoveTaskIn(BaseModel):
    task_id: uuid.UUID
    date: date
    hour: int = Field(ge=0, le=23)


@router.get("/timeline")
def get_timeline(
    date: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns the full 24-hour breakdown (0 to 24 with 1-hr step) for the specified date."""
    target_date = date or today_local()
    return calendar_service.get_24hour_day_schedule(db, user.id, target_date)


@router.get("/month")
def get_month(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Month calendar: academic events (internals, exams, holidays, deadlines) plus a per-date summary of
    college periods, busy hours and learning tasks. Defaults to the current month."""
    today = today_local()
    return calendar_service.get_month_overview(db, user.id, year or today.year, month or today.month)


@router.post("/upload-timetable")
async def upload_timetable(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Uploads a timetable/academic calendar photo (printout, handwritten, or image) and extracts periods."""
    contents = await file.read()
    if not contents:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please upload a valid image file.")

    extracted = timetable_extractor.extract_timetable_from_image(
        contents,
        mime_type=file.content_type or "image/jpeg",
        use_gemini=user.gemini_allowed,  # an opted-out student's image must not go to Gemini
    )
    saved_count = calendar_service.save_extracted_timetable(db, user.id, extracted)

    # Return refreshed timeline for today
    timeline = calendar_service.get_24hour_day_schedule(db, user.id, today_local())
    events = extracted.get("calendar_events") or []
    return {
        "ok": True,
        "saved_periods": saved_count,
        "source": extracted.get("source"),
        # True when the image could not be read by the vision model and a sample VTU template was stored instead
        "is_sample": extracted.get("source") != "gemini_vision",
        "calendar_events_found": len(events),
        "calendar_events": events,
        "timeline": timeline,
    }


@router.post("/busy")
def set_busy_slot(
    payload: BusyIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Marks a specific hour as 'busy with other work' and dynamically shifts any scheduled learning."""
    return calendar_service.mark_slot_busy(
        db, user.id, payload.date, payload.hour, payload.reason
    )


@router.delete("/slot/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_slot(
    slot_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    calendar_service.clear_busy_slot(db, user.id, slot_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/move-task")
def move_task(
    payload: MoveTaskIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Student dynamically changes the learning slot to another hour or date."""
    return calendar_service.move_task_hour(
        db, user.id, payload.task_id, payload.date, payload.hour
    )
