from pydantic import BaseModel, Field, field_validator, model_validator

MAX_GOALS = 3


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    for s in items:
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s)
    return out


class ProfileOut(BaseModel):
    branch: str | None = None
    semester: int | None = None
    interests: list[str] = []
    weekly_hours: float | None = None
    career_goal_id: str | None = None
    career_goal_ids: list[str] = []
    skill_ids: list[str] = []
    pseudonym_id: str
    gemini_allowed: bool = False


class ProfileIn(BaseModel):
    branch: str | None = Field(default=None, max_length=20)
    semester: int | None = Field(default=None, ge=1, le=8)
    interests: list[str] = Field(default_factory=list, max_length=20)
    weekly_hours: float | None = Field(default=None, ge=0, le=168)
    career_goal_id: str | None = Field(default=None, max_length=60)  # kept for older clients: means "one goal"
    career_goal_ids: list[str] | None = Field(default=None, max_length=MAX_GOALS)
    skill_ids: list[str] = Field(default_factory=list, max_length=60)

    @model_validator(mode="after")
    def _goals(self):
        ids = self.career_goal_ids
        if ids is None:  # old client sent only career_goal_id
            ids = [self.career_goal_id] if self.career_goal_id else []
        ids = _dedupe([str(g).strip()[:60] for g in ids if str(g).strip()])
        if len(ids) > MAX_GOALS:
            raise ValueError(f"Choose at most {MAX_GOALS} career goals.")
        self.career_goal_ids = ids
        self.career_goal_id = ids[0] if ids else None  # the first one is the primary goal
        return self

    @field_validator("skill_ids")
    @classmethod
    def _clean_skills(cls, v: list[str]) -> list[str]:
        return _dedupe([str(s).strip()[:60] for s in v if str(s).strip()])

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
