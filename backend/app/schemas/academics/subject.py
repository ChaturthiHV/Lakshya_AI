from datetime import date

from pydantic import BaseModel, Field, model_validator


class SubjectInputsIn(BaseModel):
    difficulty: int | None = Field(default=None, ge=1, le=5)
    internal_score: float | None = Field(default=None, ge=0, le=1000)
    assignment_score: float | None = Field(default=None, ge=0, le=1000)
    exam_date: date | None = None
    internal_date: date | None = None
    assignment_date: date | None = None


class ModuleOut(BaseModel):
    module_no: int
    module_title: str


class SubjectOut(BaseModel):
    subject_id: str
    code: str
    name: str
    credits: int
    type: str
    scheme_year: int
    difficulty: int | None = None
    exam_date: str | None = None
    internal_score: float | None = None
    assignment_score: float | None = None
    internal_date: str | None = None
    assignment_date: str | None = None
    modules: list[ModuleOut] = []
