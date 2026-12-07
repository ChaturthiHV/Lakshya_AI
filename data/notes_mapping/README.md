# Notes mapping (from the Drive links sheet)
- Lakshya_Notes_Mapping.xlsx: full workbook (Source_Resources, Missing_Report, Subject_Branch_Map, Import_By_Branch, Needs_Your_Decision).
- import_by_branch.csv: one row per resource per branch (same Drive link copied to branches sharing a subject). Not yet loaded by any importer.
- Branch sharing marked "Verify" is an assumption; check against your college scheme PDF.
- needs_your_decision.csv: entries with no subject code, not imported.
- Known app issues: folder links are rejected by parsers.extract_drive_file_id; note_resources.module_id is NOT NULL.

## Loaded into the app automatically
backend/app/services/notes_loader.py reads import_by_branch.csv on startup (idempotent) and creates subjects, 5 modules each,
module notes (viewer + download) and "More resources" (question banks, papers, textbooks, lab files, folders).
Manual run: cd backend && python -m app.services.notes_loader
- 2026-12: merged VTU_All_Module_Links_Merged.xlsx (549 branch rows: sem 3-6 missed modules, complete notes, QBs, PYQ folders). Sem 6 CSE/ISE/CSD/ECE subjects (BCS601, BCS602, BCG601, BIS601, BIS602, BEC601, BEC602) are created by the loader.
