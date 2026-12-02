# Modules + YouTube links (from VTU_2022_Syllabus_Workbook.xlsx)
Rebuild CSVs: python scripts/build_modules_yt_csv.py
- modules.csv: module titles + descriptions (and subject-level descriptions/credits). Semesters 3-8 are kept; the workbook only has 5-8.
- youtube_links.csv: links tied to one subject (and to a module where the search text says "Module n").
- needs_review.csv: skipped grouped/elective rows and generic YouTube links that could not be tied to one subject.
IMPORTANT: every "YT link" in the workbook is a YouTube SEARCH URL, not a video or playlist. They open YouTube search results.
They cannot be embedded; replace them with real video/playlist links later (admin YouTube form needs an 11-character video ID).
Loaded on startup by backend/app/services/modules_yt_loader.py (or: cd backend && python -m app.services.modules_yt_loader).
Codes for AIML/CSD in the workbook (BAI501, BCG501...) differ from the notes sheet (BCS501...). Verify against the VTU scheme PDF.
