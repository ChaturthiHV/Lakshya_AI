from app.services.learning.resource_service import in_window, level_window
from tests.test_helpers_assessment import take_assessment


def test_window_math():
    assert level_window(0) == (1, 1) and level_window(1) == (1, 2) and level_window(3) == (3, 4) and level_window(4) == (4, 4)
    assert in_window("beginner", 0) and not in_window("developing", 0) and in_window("proficient", 3)


def test_resources_listing_and_level_match(client, ready):
    all_ = client.get("/resources", params={"subject_code": "T21DB"}, headers=ready).json()
    assert {l["link_id"] for l in all_} == {"l1", "l2"}
    matched = client.get("/resources", params={"subject_code": "T21DB", "level_match": "true"}, headers=ready).json()
    assert {l["link_id"] for l in matched} == {"l1"}  # level 0 student sees beginner only


def test_vtu_links(client, ready):
    assert client.get("/resources/vtu", headers=ready).json() == [{"title": "VTU portal", "url": "https://example.test/vtu", "resource_type": "portal"}]


def test_courses_suggestions_fit_filters_by_time_and_skips_ok_skills(client, ready):
    s = {x["skill_id"]: x for x in client.get("/courses/suggestions", params={"fit": "true"}, headers=ready).json()}
    assert {c["course_id"] for c in s["py"]["courses"]} == {"c2"}  # the 400 h course does not fit 14 h/week
    every = {x["skill_id"]: x for x in client.get("/courses/suggestions", headers=ready).json()}
    assert {c["course_id"] for c in every["py"]["courses"]} == {"c2", "c3"}
    take_assessment(client, ready)
    assert client.get("/courses/suggestions", headers=ready).json() == []  # nothing left in the gap


def test_course_list_filters(client, ready):
    assert len(client.get("/courses", params={"skill_id": "py"}, headers=ready).json()) == 2
