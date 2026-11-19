from pydantic import BaseModel


class SnapshotOut(BaseModel):
    date: str
    planned: int
    completed: int


class ProgressOut(BaseModel):
    completion_rate: float | None
    velocity: int | None  # average completed minutes per day over the last 7 days
    snapshots: list[SnapshotOut]


class RiskOut(BaseModel):
    status: str
    reasons: list[str]
