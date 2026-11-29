"""Unit tests for Drive/YouTube parsers, date validation, NetworkX cycle rejection, and RapidFuzz matching."""
from app.services.graph_matching import (
    extract_skills_with_rapidfuzz,
    group_question_bank_by_module,
    map_question_to_module_number,
    match_goal_by_text,
    would_create_cycle,
)
from app.services.parsers import (
    build_drive_urls,
    extract_drive_file_id,
    extract_youtube_video_id,
    validate_calendar_row,
)


def test_drive_and_youtube_parsers():
    fid = extract_drive_file_id("https://drive.google.com/file/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs/view?usp=sharing")
    assert fid == "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs"
    urls = build_drive_urls(fid)
    assert urls["preview_url"].endswith("/preview")
    assert "export=download" in urls["download_url"]
    assert extract_drive_file_id("https://evil.example.com/file.pdf") is None

    assert extract_youtube_video_id("https://www.youtube.com/watch?v=GFQaEYEc8_8") == "GFQaEYEc8_8"
    assert extract_youtube_video_id("https://youtu.be/GFQaEYEc8_8") == "GFQaEYEc8_8"
    assert extract_youtube_video_id("https://vimeo.com/12345") is None


def test_calendar_date_validation():
    ok = validate_calendar_row({"title": "DBMS Internal", "event_type": "internal test", "start_date": "2026-12-03"}, "2026-09-01", "2027-01-31")
    assert ok["valid"] is True
    assert ok["start_written"] == "3 December 2026"

    bad = validate_calendar_row({"title": "Bad", "start_date": "2026-12-10", "end_date": "2026-12-05"})
    assert bad["valid"] is False
    assert any("before start" in e for e in bad["errors"])


def test_prerequisite_cycle_rejection():
    skills = [{"id": 1, "name": "SQL"}, {"id": 2, "name": "Data Modelling"}, {"id": 3, "name": "Power BI"}]
    edges = [(1, 2), (2, 3)]
    assert would_create_cycle(skills, edges, 3, 1) is True
    assert would_create_cycle(skills, edges, 1, 1) is True
    assert would_create_cycle(skills, edges, 1, 3) is False


def test_rapidfuzz_and_question_grouping():
    goals = [{"id": 1, "name": "Data Analyst"}, {"id": 2, "name": "Web Developer"}]
    m = match_goal_by_text("data analyt", goals)
    assert m is not None and m["id"] == 1

    skills = [{"id": 1, "name": "SQL"}, {"id": 2, "name": "Python"}]
    res = extract_skills_with_rapidfuzz("Looking for Python and SQL joins experience", skills, ["Spark"])
    assert set(res["matched_skill_ids"]) == {1, 2}
    assert "Spark" in res["unknown_keywords"]

    assert map_question_to_module_number("1", "VTU_5_MOD") == 1
    assert map_question_to_module_number("6", "VTU_5_MOD") == 3

    grouped = group_question_bank_by_module([
        {"id": 1, "module_number": 3, "text": "Explain 1NF, 2NF and 3NF with example.", "marks": 10},
        {"id": 2, "module_number": 3, "text": "Explain 1NF 2NF and 3NF with suitable examples", "marks": 10},
    ])
    assert grouped[0]["questions"][0]["repeat_count"] == 2
