from app.services.academics.attendance_service import classes_needed


def test_known_values():
    assert classes_needed(20, 14) == 4
    assert classes_needed(4, 3) == 0  # exactly 75%
    assert classes_needed(0, 0) == 0
    assert classes_needed(10, 0) == 30  # (0+30)/(10+30) = 75%
