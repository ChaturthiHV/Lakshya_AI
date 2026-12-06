"""Class-period window (commencement * -> last working day) and the 'tell Lakshya' language parser."""
from datetime import date

from app.services import calendar_window as cw
from app.services import planner_nlu as nlu
from app.services import scheduler as sc

CAL_TEXT = """
1 Last date for registration 02-02-2026
2 *Commencement of Classes 09-02-2026
3 Maha Shivaratri 15-02-2026
4 CIE-1 16-03-2026
5 Last Working Day 30-05-2026
6 Theory exams 10-06-2026
"""


def test_window_found_in_text_prefers_starred_commencement():
    c, e, star = cw.find_window_in_text(CAL_TEXT)
    assert (c, e, star) == ("2026-02-09", "2026-05-30", True)


def test_rows_before_commencement_dropped_and_exams_after_flagged():
    rows = [
        {"title": "Last date for registration", "event_type": "other", "start_date": "2026-02-02"},
        {"title": "Commencement of Classes*", "event_type": "semester start or end", "start_date": "2026-02-09", "starred": True},
        {"title": "CIE-1", "event_type": "internal test", "start_date": "2026-03-16"},
        {"title": "Last Working Day", "event_type": "semester start or end", "start_date": "2026-05-30"},
        {"title": "Theory exams", "event_type": "theory exam", "start_date": "2026-06-10"},
    ]
    out = cw.finalize_calendar_rows(rows, CAL_TEXT)
    titles = [r["title"] for r in out["rows"]]
    assert "Last date for registration" not in titles
    assert out["dropped_before_commencement"] == 1
    exam = next(r for r in out["rows"] if r["title"] == "Theory exams")
    assert exam["in_window"] is False
    assert next(r for r in out["rows"] if r["title"] == "CIE-1")["in_window"] is True


def test_text_only_fallback_adds_boundary_rows():
    out = cw.finalize_calendar_rows([], CAL_TEXT)
    assert out["window"]["commencement"] == "2026-02-09"
    assert {r["title"] for r in out["rows"]} == {"Commencement of classes", "Last working day"}


def test_no_classes_outside_class_period():
    classes = [{"day_of_week": 0, "start_time": "09:00", "end_time": "10:00", "label": "DBMS"}]
    evs = [
        {"scope": "student", "title": "Commencement of classes", "start_date": "2026-02-09", "end_date": "2026-02-09", "event_type": "semester start or end"},
        {"scope": "student", "title": "Last working day", "start_date": "2026-05-30", "end_date": "2026-05-30", "event_type": "semester start or end"},
    ]
    has = lambda d: sc.build_day_layers(date.fromisoformat(d), {}, classes, evs, [])["has_classes"]  # noqa: E731
    assert not has("2026-02-02") and has("2026-02-09") and not has("2026-06-01")


def test_planner_text_understanding():
    today = date(2026, 12, 3)  # Thursday
    ends = {3: "15:30"}
    one = lambda t: nlu.normalize_changes(nlu.rules_parse(t, today), today, ends)[0]  # noqa: E731
    busy = one("I am busy tomorrow from 2 to 6")
    assert (busy["type"], busy["start_date"], busy["start_time"], busy["end_time"]) == ("busy", "2026-12-04", "14:00", "18:00")
    assert one("Tomorrow is a holiday")["type"] == "holiday"
    ext = one("DBMS class got extended till 5 pm today")
    assert (ext["type"], ext["start_time"], ext["end_time"]) == ("class_extended", "15:30", "17:00")
    assert one("I'm not feeling well today")["type"] == "unwell"
    both = nlu.normalize_changes(nlu.rules_parse("Wedding on Saturday 10 am to 6 pm. Also no classes on monday", today), today, ends)
    assert [c["type"] for c in both] == ["busy", "class_cancelled"]


def test_star_or_bold_date_means_holiday():
    rows = [
        {"title": "Commencement of Classes*", "event_type": "semester start or end", "start_date": "2026-02-09", "starred": True},
        {"title": "Maha Shivaratri *", "event_type": "other", "start_date": "2026-02-15"},
        {"title": "Founders day [BOLD]", "event_type": "other", "start_date": "2026-03-02"},
        {"title": "Sports day", "event_type": "fest", "start_date": "2026-03-05", "holiday_marked": True},
        {"title": "CIE-1", "event_type": "internal test", "start_date": "2026-03-16"},
        {"title": "Last Working Day", "event_type": "semester start or end", "start_date": "2026-05-30"},
    ]
    out = cw.finalize_calendar_rows(rows, "")
    by = {r["title"]: r for r in out["rows"]}
    assert by["Maha Shivaratri"]["event_type"] == "holiday"
    assert by["Founders day"]["event_type"] == "holiday"
    assert by["Sports day"]["event_type"] == "holiday"
    assert by["CIE-1"]["event_type"] == "internal test"
    assert by["Commencement of Classes*"]["event_type"] != "holiday"
    assert out["window"]["holidays"] == 3
