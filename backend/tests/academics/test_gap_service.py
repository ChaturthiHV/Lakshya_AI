from app.services.academics.gap_service import _status


def test_status_rules():
    assert _status(0, 3) == "missing"
    assert _status(1, 3) == "weak"
    assert _status(3, 3) == "ok"
    assert _status(4, 3) == "ok"
