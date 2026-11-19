"""Shapes planning hands to other modules (dashboard, copilot, daily job)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

TASK_STATUSES = ("pending", "done", "partly", "missed")
CHECKIN_STATUSES = ("done", "partly", "missed")
TASK_KINDS = ("academic", "career", "buffer")


@dataclass
class TaskDTO:
    task_id: str
    day: date
    title: str
    subject_name: str
    kind: str
    minutes: int
    status: str
    link: dict | None = None

    def as_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "subject_name": self.subject_name,
            "kind": self.kind,
            "minutes": self.minutes,
            "status": self.status,
            "link": self.link,
        }


@dataclass
class RiskDTO:
    status: str  # On Track | At Risk | Critical
    reasons: list[str] = field(default_factory=list)
