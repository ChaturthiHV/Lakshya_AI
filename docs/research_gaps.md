# Research gaps and honest limits

Merge each module's `docs/report/*_sections.md` notes here for the final report. Starting list of what the system does **not** do or cannot claim:

- **Rule-based, not learned.** The priority score, risk status and level calculation are hand-written rules with named assumptions in `backend/planner/config.py` and `level_calculator.py`. No model was trained. Reinforcement learning is future work.
- **Weights are assumptions.** None of the weights or cut-offs was fitted to real student data. The simulation varies them, but only under assumed student behaviour.
- **Starvation of low-priority subjects.** The first simulation run showed the least-prepared subject doing worse than under an equal split. A per-subject minimum is a candidate fix (see `evaluation/README.md`).
- **Attendance rule.** 75% is an assumption until `data/vtu/attendance_rule.md` has a checked source.
- **Scores need a scale.** A raw internal or assignment score is used only when `assessment_rules` has the maximum marks for that scheme; otherwise it is ignored, not guessed.
- **Course durations.** The feasibility check counts only skills that have a real duration on file; it reports the rest as unknown.
- **Self-rated levels.** With no quiz questions for a skill, the level comes from the student's own rating, capped at "developing".
- **Gemini.** Used only for JD skill extraction and the copilot, only with consent, and only with pseudonymous data. Output is validated; the planner never depends on it.
- **Pilot size.** A small usability pilot cannot show learning gains.
- **No email verification, password reset or refresh tokens.**
