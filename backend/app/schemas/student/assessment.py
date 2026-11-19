import uuid
from typing import Literal

from pydantic import BaseModel, Field


class QuizQuestionOut(BaseModel):
    question_id: str
    skill_id: str
    skill_name: str
    question: str
    options: dict[str, str]  # never contains the correct answer


class QuizSkillOut(BaseModel):
    skill_id: str
    name: str


class QuizOut(BaseModel):
    attempt_id: uuid.UUID
    questions: list[QuizQuestionOut]
    skills: list[QuizSkillOut]


class AnswerIn(BaseModel):
    question_id: str
    option: Literal["a", "b", "c", "d"]


class SelfRatingIn(BaseModel):
    skill_id: str
    rating: int = Field(ge=1, le=5)


class SubmitIn(BaseModel):
    attempt_id: uuid.UUID
    answers: list[AnswerIn] = Field(default_factory=list, max_length=200)
    self_ratings: list[SelfRatingIn] = Field(default_factory=list, max_length=100)


class LevelOut(BaseModel):
    skill_id: str
    name: str
    level: int


class SubmitOut(BaseModel):
    score: float | None
    levels: list[LevelOut]


class AttemptOut(BaseModel):
    attempt_id: uuid.UUID
    goal_id: str
    submitted_at: str | None
    score: float | None
