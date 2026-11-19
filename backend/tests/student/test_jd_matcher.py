from app.services.student.jd_skill_matcher import match_phrases

CAT = [("sql", "SQL"), ("py", "Python"), ("rest", "REST APIs"), ("dsa", "Data Structures")]


def test_matches_close_names_and_ignores_unknown():
    out = match_phrases([("python", "must"), ("sql ", "good"), ("Kubernetes", "must")], CAT)
    assert {m.skill_id for m in out} == {"py", "sql"}


def test_must_beats_good_and_one_row_per_skill():
    out = match_phrases([("SQL", "good"), ("sql", "must")], CAT)
    assert len(out) == 1 and out[0].importance == "must"


def test_empty_catalog():
    assert match_phrases([("sql", "must")], []) == []


def test_normalises_punctuation():
    assert match_phrases([("REST-APIs", "good")], CAT)[0].skill_id == "rest"
