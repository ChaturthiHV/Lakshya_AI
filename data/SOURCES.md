# Data sources and what still needs checking
- subjects.csv: VTU CSE 2022 scheme, semesters 3 and 4. Codes and names taken from college pages that mirror the VTU scheme (atme.edu.in, ajiet.edu.in) and the CSE scheme document. Codes can differ by branch and college (for example BCG codes in some pages). Compare with https://vtu.ac.in/b-e-scheme-syllabus/ for your batch before use. Credits are not included because they were not verified.
- skills.csv: topic names that match subjects above. Subject-to-skill mapping still needs faculty review.
- resources.csv: only links that were opened in search results. Level is a judgement. Hours are blank until someone measures them. Add more via the Admin page.
- Not included (no verified source yet): projects, courses, quiz questions, prerequisite edges, semesters 1, 2 and 5 to 8.

## Bulk load from the author's working files (2026-11-22)
Built by `backend/scripts/build_data_from_sources.py`; counts and caveats are in `data/BUILD_REPORT.md`.
- Rows labelled `Gap-fill ... (not web-verified)` have no URL on purpose. They load, and the label stays in the database. Review them before the demo: 238 skills, 99 career goals, 963 goal-skill links, 564 prerequisite edges.
- Subjects and modules come from the VTU syllabus workbook. The workbook has no URLs or dates, so those rows cite the VTU scheme page and the 2026-11-21 check date that the author's `subject_skill_map` rows give for the same page.
- `credits` is 0 for every subject (not in any input). The planner treats 0 as unknown.
- All YouTube links are YouTube search pages, loaded with level `beginner` as a default. A student at level 2 or higher will not see them when level matching is on.
- The older root-level `skills.csv`, `subjects.csv` and `resources.csv` are not read by the importer.
