import uuid

from pydantic import BaseModel


class TaskOut(BaseModel):
    task_id: uuid.UUID
    title: str
    subject_name: str
    kind: str
    minutes: int
    status: str
    link: dict | None = None


class DayOut(BaseModel):
    date: str
    tasks: list[TaskOut]


class WeekOut(BaseModel):
    week_start: str
    buffer_minutes: int
    min_plan: bool
    notes: list[str] = []
    days: list[DayOut]


class MinPlanIn(BaseModel):
    enabled: bool


class WhyPart(BaseModel):
    label: str
    value: str


class WhyOut(BaseModel):
    summary: str
    parts: list[WhyPart]
