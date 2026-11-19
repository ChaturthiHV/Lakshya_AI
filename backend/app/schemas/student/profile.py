from pydantic import BaseModel, Field, field_validator


class ProfileOut(BaseModel):
    branch: str | None = None
    semester: int | None = None
    interests: list[str] = []
    weekly_hours: float | None = None
    career_goal_id: str | None = None
    pseudonym_id: str
    gemini_allowed: bool = False


class ProfileIn(BaseModel):
    branch: str | None = Field(default=None, max_length=20)
    semester: int | None = Field(default=None, ge=1, le=8)
    interests: list[str] = Field(default_factory=list, max_length=20)
    weekly_hours: float | None = Field(default=None, ge=0, le=168)
    career_goal_id: str | None = Field(default=None, max_length=60)

    @field_validator("interests")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for s in v:
            s = " ".join(str(s).split())[:60]
            if s and s.lower() not in {o.lower() for o in out}:
                out.append(s)
        return out

    @field_validator("branch", "career_goal_id")
    @classmethod
    def _blank_to_none(cls, v: str | None) -> str | None:
        return v.strip() or None if v else None


class SkillLevelOut(BaseModel):
    skill_id: str
    name: str
    level: int
