from pydantic import BaseModel


class BranchOut(BaseModel):
    code: str
    name: str
    supported: bool


class CareerGoalOut(BaseModel):
    goal_id: str
    name: str
    description: str | None = None


class SkillOut(BaseModel):
    skill_id: str
    name: str
