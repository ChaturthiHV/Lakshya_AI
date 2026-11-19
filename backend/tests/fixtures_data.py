"""SYNTHETIC test data. Not real VTU data and never loaded outside the test suite.
The URLs use example.test on purpose."""

SRC = "https://example.test/source,Test fixture,2026-11-01"


def _rows(header: str, rows: list[str]) -> bytes:
    return (header + ",source_url,source_name,date_checked\n" + "\n".join(f"{r},{SRC}" for r in rows) + "\n").encode()


SKILLS = _rows("skill_id,name,category", ["db,Database Fundamentals,core", "sql,SQL,core", "py,Python,core", "dsa,Data Structures,core", "web,Web Basics,core"])
SUBJECTS = _rows(
    "subject_id,code,name,credits,type,scheme_year,branch_code,branch_name,semester",
    ["CS5-DBMS,T21DB,DBMS,4,theory,2022,CS,Computer Science,5", "CS5-OS,T21OS,Operating Systems,3,theory,2022,CS,Computer Science,5", "EC5-X,T21EC,Signals,3,theory,2022,EC,Electronics,5"],
)
MODULES = _rows("subject_id,module_no,title", ["CS5-DBMS,1,Intro to databases", "CS5-DBMS,2,Normalization"])
GOALS = _rows("goal_id,name,description,branches", ["g1,Test Goal,A goal for tests,*", "g2,CS Only Goal,Only CS,CS"])
GOAL_SKILLS = _rows("goal_id,skill_id,target_level,importance", ["g1,sql,3,must_have", "g1,py,3,must_have", "g1,dsa,2,good_to_have"])
SUBJECT_MAP = _rows("subject_id,skill_id", ["CS5-DBMS,db", "CS5-DBMS,sql", "CS5-OS,dsa"])
PREREQS = _rows("skill_id,prerequisite_id", ["sql,db", "web,py"])
QUESTIONS = _rows(
    "question_id,skill_id,question,option_a,option_b,option_c,option_d,correct_option",
    [f"q-{s}-{i},{s},Question {i} about {s}?,A{i},B{i},C{i},D{i},a" for s in ("sql", "py") for i in range(1, 4)],
)
LINKS = _rows(
    "link_id,subject_code,module_no,title,url,link_type,provider_or_channel,level,language,duration_min",
    ["l1,T21DB,1,DBMS intro,https://example.test/l1,video,Chan,beginner,English,45", "l2,T21DB,2,DBMS advanced,https://example.test/l2,video,Chan,proficient,English,90"],
)
VTU = _rows("title,url,resource_type", ["VTU portal,https://example.test/vtu,portal"])
PROJECTS = _rows(
    "project_id,title,project_type,difficulty_level,min_semester,description,repo_url,licence",
    ["p1,Test DB app,mini,beginner,3,A small database app,https://example.test/p1,MIT", "p2,Hard thing,major,proficient,7,Hard,https://example.test/p2,MIT"],
)
PROJECT_SKILLS = _rows("project_id,skill_id", ["p1,sql", "p2,py"])
COURSES = _rows(
    "course_id,skill_id,title,provider,url,duration_hours,cost,level,language",
    ["c1,sql,SQL basics,Prov,https://example.test/c1,10,free,beginner,English", "c2,py,Python basics,Prov,https://example.test/c2,20,free,beginner,English", "c3,py,Python long,Prov,https://example.test/c3,400,free,beginner,English"],
)
RULES = _rows("rule_id,scheme_year,component,max_marks,note", ["r1,2022,internal,50,test", "r2,2022,assignment,25,test"])
CALENDAR = _rows("event_id,branch_code,semester,event_type,start_date,end_date,description", ["e1,*,5,semester_exam,2027-01-10,2027-01-25,test window"])

ORDER = [
    ("skills", SKILLS), ("subjects", SUBJECTS), ("subject_modules", MODULES), ("career_goals", GOALS), ("career_goal_skills", GOAL_SKILLS),
    ("subject_skill_map", SUBJECT_MAP), ("prerequisites", PREREQS), ("quiz_questions", QUESTIONS), ("subject_links", LINKS),
    ("vtu_official_links", VTU), ("projects", PROJECTS), ("project_skills", PROJECT_SKILLS), ("courses", COURSES),
    ("assessment_rules", RULES), ("exam_calendar", CALENDAR),
]
