"""Starter catalog loader: data/csv -> skills, career goals, goal skills, prerequisites."""
from __future__ import annotations

import csv

import pytest

from app.models import CareerGoal, GoalSkillReq, Skill, SkillPrerequisite
from app.services.catalog_loader import CSV_DIR, has_cycle, load_catalog, parse_catalog


def _count_rows(name: str) -> int:
    with (CSV_DIR / name).open(newline="", encoding="utf-8-sig") as f:
        return sum(1 for _ in csv.DictReader(f))


def test_shipped_csvs_are_valid():
    data = parse_catalog()
    assert len(data["skills"]) == _count_rows("01_skills.csv")
    assert len(data["goals"]) == _count_rows("02_career_goals.csv")
    assert len(data["goal_skills"]) == _count_rows("03_goal_skills.csv")
    assert len(data["prerequisites"]) == _count_rows("04_skill_prerequisites.csv")


def test_load_is_idempotent_and_updates_seed_rows(db_and_client):
    _, Session = db_and_client
    with Session() as db:
        first = load_catalog(db)
        assert first["skills"]["created"] > 0 and first["goals"]["created"] > 0
        second = load_catalog(db)
        for counts in second.values():
            assert counts["created"] == 0 and counts["updated"] == 0
        # one row per CSV name, no duplicates of the demo-seed skills
        assert db.query(Skill).filter(Skill.name == "SQL").count() == 1
        assert db.query(CareerGoal).filter(CareerGoal.name == "Data Analyst").count() == 1
        assert db.query(GoalSkillReq).count() >= _count_rows("03_goal_skills.csv")
        assert db.query(SkillPrerequisite).count() >= _count_rows("04_skill_prerequisites.csv")


def test_bad_rows_and_cycles_are_rejected(tmp_path):
    (tmp_path / "01_skills.csv").write_text("name\nA\nB\n")
    (tmp_path / "02_career_goals.csv").write_text("name\nG\n")
    (tmp_path / "03_goal_skills.csv").write_text("goal,skill,required_level\nG,A,9\nG,Nope,3\n")
    (tmp_path / "04_skill_prerequisites.csv").write_text("skill,prerequisite\nA,B\nB,A\n")
    with pytest.raises(ValueError) as exc:
        parse_catalog(tmp_path)
    assert "required_level" in str(exc.value) and "unknown skill 'Nope'" in str(exc.value)

    (tmp_path / "03_goal_skills.csv").write_text("goal,skill,required_level\nG,A,3\n")
    with pytest.raises(ValueError, match="cycle"):
        parse_catalog(tmp_path)


def test_has_cycle_helper():
    assert has_cycle([1, 2, 3], [(1, 2), (2, 3), (3, 1)])
    assert has_cycle([1], [(1, 1)])
    assert not has_cycle([1, 2, 3], [(1, 2), (2, 3)])
