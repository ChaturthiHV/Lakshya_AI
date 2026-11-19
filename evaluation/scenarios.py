"""Scenarios and student models for the simulation (feature 96).

EVERY NUMBER IN THIS FILE IS A NAMED ASSUMPTION, not a measurement. They describe how simulated students
behave so that two planners can be compared under the same conditions. If data/simulation/parameters.csv has
rows, they override the defaults below (columns: parameter, value, meaning, assumption_note).
"""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

START = date(2026, 11, 16)  # a Monday
HORIZON_DAYS = 21

DEFAULTS = {
    "n_students": 200,
    "seed": 2026,
    "weekly_hours_min": 8,
    "weekly_hours_max": 24,
    "n_subjects_min": 3,
    "n_subjects_max": 5,
    "need_minutes_per_credit": 240,  # minutes of study a subject needs per credit before its exam
    "p_complete_min": 0.45,  # chance a student does a planned block on a given day, low end
    "p_complete_max": 0.90,  # ... high end
    "overload_penalty": 0.25,  # extra drop in completion chance on days planned above 90% of capacity
    "prepared_threshold": 0.70,  # share of needed minutes that counts as "prepared"
}


def load_parameters(path: Path | None = None) -> dict:
    params = dict(DEFAULTS)
    path = path or Path(__file__).resolve().parents[1] / "data" / "simulation" / "parameters.csv"
    if path.exists():
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                k = (row.get("parameter") or "").strip()
                if k in params and row.get("value", "").strip():
                    params[k] = type(DEFAULTS[k])(float(row["value"]))
    return params


@dataclass
class SimSubject:
    subject_id: str
    credits: int
    exam_day: int  # day index from START
    difficulty: int
    need_minutes: int


@dataclass
class SimStudent:
    student_id: int
    weekly_hours: float
    p_complete: float
    subjects: list[SimSubject] = field(default_factory=list)

    @property
    def day_capacity(self) -> int:
        return int(self.weekly_hours * 60 / 7 // 15 * 15)


def make_students(params: dict | None = None) -> list[SimStudent]:
    p = params or load_parameters()
    rng = random.Random(int(p["seed"]))
    out = []
    for i in range(int(p["n_students"])):
        n = rng.randint(int(p["n_subjects_min"]), int(p["n_subjects_max"]))
        subjects = []
        for j in range(n):
            credits = rng.choice([2, 3, 4])
            subjects.append(
                SimSubject(f"s{j}", credits, rng.randint(9, HORIZON_DAYS - 1), rng.randint(1, 5), credits * int(p["need_minutes_per_credit"]))
            )
        out.append(
            SimStudent(i, rng.uniform(p["weekly_hours_min"], p["weekly_hours_max"]), rng.uniform(p["p_complete_min"], p["p_complete_max"]), subjects)
        )
    return out


def day_date(index: int) -> date:
    return START + timedelta(days=index)
