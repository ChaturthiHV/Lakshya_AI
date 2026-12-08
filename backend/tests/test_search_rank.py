from app.services.search_rank import score


def test_subject_found_by_name_code_short_form_and_typo():
    name, code = "Database Management Systems", "BCS403"
    for q in ("database", "data manag", "BCS403", "bcs4", "dbms", "databse"):
        assert score(q, name, code) > 0, q


def test_exact_beats_partial_and_unrelated_is_hidden():
    assert score("java", "Java") > score("java", "JavaScript") > 0
    assert score("python", "Operating Systems", "BCS303") == 0


def test_module_number_is_exact():
    assert score("module 1", "Trees", extra="module 1 Data Structures") > 0
    assert score("module 1", "Trees", extra="module 10 Data Structures") == 0
