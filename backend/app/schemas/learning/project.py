from pydantic import BaseModel


class ProjectOut(BaseModel):
    project_id: str
    title: str
    project_type: str
    difficulty_level: str
    min_semester: int
    description: str
    repo_url: str
    licence: str
    skills: list[str]
    reason: str | None = None
