"""Shapes learning hands to other modules."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LinkDTO:
    title: str
    url: str
    duration_min: int | None

    def as_dict(self) -> dict:
        return {"title": self.title, "url": self.url, "duration_min": self.duration_min}
