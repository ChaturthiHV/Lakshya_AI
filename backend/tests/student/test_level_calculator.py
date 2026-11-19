from app.services.student.level_calculator import CAP_WITHOUT_QUIZ, compute_level, level_from_score


def test_cutoffs():
    assert [level_from_score(x) for x in (0, 0.19, 0.2, 0.4, 0.6, 0.8, 1)] == [0, 0, 1, 2, 3, 4, 4]


def test_quiz_and_rating_combine():
    assert compute_level(3, 3, 5) == 4
    assert compute_level(0, 3, 1) == 0
    assert compute_level(3, 3, 1) == 3  # 0.7 only


def test_self_rating_alone_is_capped():
    assert compute_level(0, 0, 5) == CAP_WITHOUT_QUIZ
    assert compute_level(0, 0, None) == 0


def test_monotonic_in_accuracy():
    levels = [compute_level(c, 4, 3) for c in range(5)]
    assert levels == sorted(levels)
