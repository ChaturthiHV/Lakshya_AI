from pydantic import BaseModel


class GapItemOut(BaseModel):
    skill_id: str
    name: str
    current_level: int
    target_level: int
    status: str
    high_priority: bool
    blocked_by: list[str]


class SkillGapOut(BaseModel):
    goal_name: str
    items: list[GapItemOut]


class FeasibilityOut(BaseModel):
    feasible: bool | None
    required_hours: float | None
    available_hours: float | None
    message: str
