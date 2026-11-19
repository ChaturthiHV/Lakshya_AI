import uuid
from typing import Literal

from pydantic import BaseModel, Field


class AnalyzeIn(BaseModel):
    jd_text: str = Field(min_length=30, max_length=20000)
    role_title: str | None = Field(default=None, max_length=160)


class JDSkillOut(BaseModel):
    skill_id: str
    name: str
    score: float | None = None  # fuzzy match percent, 0-100
    importance: Literal["must", "good"]


class AnalyzeOut(BaseModel):
    analysis_id: uuid.UUID
    skills: list[JDSkillOut]


class SaveSkillIn(BaseModel):
    skill_id: str
    importance: Literal["must", "good"]


class SaveIn(BaseModel):
    analysis_id: uuid.UUID | None = None  # null when the student picked skills by hand (Gemini off)
    role_title: str | None = Field(default=None, max_length=160)
    skills: list[SaveSkillIn] = Field(min_length=1, max_length=60)


class SaveOut(BaseModel):
    analysis_id: uuid.UUID


class SkillRef(BaseModel):
    skill_id: str
    name: str


class RoleGapOut(BaseModel):
    must_have: list[SkillRef]
    good_to_have: list[SkillRef]
    covered: list[SkillRef]
