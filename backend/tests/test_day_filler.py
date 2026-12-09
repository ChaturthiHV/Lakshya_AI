from app.services.day_filler import fill_day
from app.services.scheduler import TimeBlock


def _day():
    return [
        TimeBlock(0, 390, "Sleep (morning)", "L1_sleep"),
        TimeBlock(540, 600, "DBMS", "L4_classes"),
        TimeBlock(615, 675, "OS", "L4_classes"),
        TimeBlock(780, 825, "Lunch", "L2_routine"),
        TimeBlock(1350, 1440, "Sleep (night)", "L1_sleep"),
    ]


def _assert_no_gap_no_overlap(blocks, pieces):
    spans = sorted([(b.start_min, b.end_min) for b in blocks] + [(p["start_min"], p["end_min"]) for p in pieces])
    assert spans[0][0] == 0 and spans[-1][1] == 1440
    assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))


def test_every_slot_is_filled_with_study_skills_and_breaks():
    blocks = _day()
    pieces = fill_day(blocks, ["Maths: Module 1"], ["Python"], day_number=0)
    _assert_no_gap_no_overlap(blocks, pieces)
    assert {p["fill_kind"] for p in pieces} == {"academic", "skill", "break"}
    short = next(p for p in pieces if p["start_min"] == 600)  # 10:00-10:15, between two classes
    assert short["title"] == "Break" and short["end_min"] == 615


def test_no_subjects_or_skills_still_fills_and_unwell_means_rest():
    blocks = _day()
    _assert_no_gap_no_overlap(blocks, fill_day(blocks, [], [], day_number=3))
    rest = fill_day(blocks, ["Maths"], ["Python"], day_number=0, unwell=True)
    assert {p["title"] for p in rest} == {"Rest"}


def test_no_subject_or_skill_is_suggested_twice_in_a_day():
    blocks = [TimeBlock(0, 390, "Sleep (morning)", "L1_sleep"), TimeBlock(1350, 1440, "Sleep (night)", "L1_sleep")]
    pieces = fill_day(blocks, ["Maths: Module 1", "Physics: Module 2"], ["Python", "SQL"], day_number=4)
    titles = [p["title"] for p in pieces if p["fill_kind"] != "break"]
    assert len(titles) == len(set(titles)) == 4  # four topics exist: each is used once, the rest of the day is free time
    assert any(p["title"] == "Free time" for p in pieces)


def test_a_subject_the_day_already_has_a_task_for_is_not_suggested():
    blocks = [TimeBlock(0, 390, "Sleep (morning)", "L1_sleep"), TimeBlock(1350, 1440, "Sleep (night)", "L1_sleep")]
    pieces = fill_day(blocks, ["Maths: Module 1", "Physics: Module 2"], ["Python"], day_number=0, avoid=["Revise Maths", "python"])
    titles = {p["title"] for p in pieces}
    assert "Maths: Module 1" not in titles and "Python" not in titles and "Physics: Module 2" in titles
