import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.check_pr_ownership import not_owned, owners_of, parse_codeowners  # noqa: E402

RULES = parse_codeowners(
    """
* @team-c
/backend/app/services/academics/ @team-d
/backend/app/services/planning/ @team-dr
/backend/app/services/planning/reschedule_service.py @team-c
/data/vtu/scheme_subjects.csv @team-d
"""
)


def test_last_match_wins_and_folders_match():
    assert owners_of("backend/app/services/academics/gap_service.py", RULES) == ["team-d"]
    assert owners_of("backend/app/services/planning/reschedule_service.py", RULES) == ["team-c"]
    assert owners_of("backend/app/services/planning/risk_service.py", RULES) == ["team-dr"]
    assert owners_of("README.md", RULES) == ["team-c"]


def test_author_flagged_only_for_foreign_files():
    files = ["backend/app/services/academics/a.py", "data/vtu/scheme_subjects.csv", "README.md"]
    assert [f for f, _ in not_owned("@Team-D", files, RULES)] == ["README.md"]
    assert not_owned("team-c", ["README.md"], RULES) == []
