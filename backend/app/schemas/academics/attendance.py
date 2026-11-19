from pydantic import BaseModel, Field


class AttendanceIn(BaseModel):
    held: int = Field(ge=0, le=1000)
    attended: int = Field(ge=0, le=1000)


class AttendanceOut(BaseModel):
    subject_id: str
    subject_code: str
    subject_name: str
    held: int
    attended: int
    percentage: float | None
    threshold: float
    alert: bool
    classes_needed: int
