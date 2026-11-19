from pydantic import BaseModel


class CourseOut(BaseModel):
    course_id: str
    title: str
    provider: str
    url: str
    duration_hours: float | None
    cost: str
    level: str
    language: str
    date_checked: str | None = None


class SkillCoursesOut(BaseModel):
    skill_id: str
    name: str
    courses: list[CourseOut]
