# CSV schema

All files are UTF-8, comma separated, with a header row. Blank lines are ignored.
**Every curated row must have `source_url` (a full http/https link), `source_name` and `date_checked` (`YYYY-MM-DD`, not in the future).**
The importer rejects a row without them.
**One exception:** a row the author has openly marked as not web-verified may leave `source_url` empty if `source_name` starts with `Gap-fill` (for example `Gap-fill: author's reading of standard curriculum order (not web-verified)`). `date_checked` is still required; for these rows it is the date the row was labelled, not a verification date. The label is stored, so unverified rows can be listed and reviewed before the demo. `link_check_log.csv` is the only exception: it is an audit trail with its own `checked_on` date.

Import order matters because later files refer to earlier ones. `python -m scripts.import_csv` (or the admin page) uses this order:
`skills`, `subjects`, `subject_modules`, `career_goals`, `career_goal_skills`, `subject_skill_map`, `prerequisites`, `quiz_questions`,
`subject_links`, `vtu_official_links`, `link_check_log`, `projects`, `project_skills`, `courses`, `exam_calendar`, `assessment_rules`.

A file is imported **all or nothing**: if one row is rejected, nothing from that file is written. Re-importing the same file updates rows
with the same id, so it is safe to repeat. Use a dry run first.

| Dataset (file) | Columns (plus the three source columns) | Rules |
|---|---|---|
| `skills` (skills/skills.csv) | `skill_id`, `name`, `category` | `skill_id` is a short stable key such as `sql`. Every other file refers to it. |
| `subjects` (vtu/scheme_subjects.csv) | `subject_id`, `code`, `name`, `credits`, `type`, `scheme_year`, `branch_code`, `branch_name`, `semester` | `semester` 1-8. `branch_code` such as `CS`. Branches shown in the app are the distinct branches in this file. |
| `subject_modules` (vtu/modules.csv) | `subject_id`, `module_no`, `title` | `subject_id` must exist. |
| `career_goals` (skills/career_goals.csv) | `goal_id`, `name`, `description`, `branches` | `branches` is `*` or branch codes joined with `\|`, e.g. `CS\|IS`. |
| `career_goal_skills` (skills/career_goal_skills.csv) | `goal_id`, `skill_id`, `target_level`, `importance` | `target_level` 1-4 (1 beginner, 2 developing, 3 competent, 4 proficient). `importance` is `must_have` or `good_to_have`. |
| `subject_skill_map` (skills/subject_skill_map.csv) | `subject_id`, `skill_id` | Both must exist. |
| `prerequisites` (graphs/prerequisites.csv) | `skill_id`, `prerequisite_id` | `prerequisite_id` must be learned before `skill_id`. A row that would create a cycle is rejected. |
| `quiz_questions` (quiz/questions.csv) | `question_id`, `skill_id`, `question`, `option_a`..`option_d`, `correct_option` | `correct_option` is `a`-`d`. Options must differ. |
| `subject_links` (links/subject_links.csv) | `link_id`, `subject_code`, `module_no`, `title`, `url`, `link_type`, `provider_or_channel`, `level`, `language`, `duration_min` | `subject_code` must match a subject `code`. `level` is `beginner`, `developing`, `competent` or `proficient`. `module_no` and `duration_min` may be empty. |
| `vtu_official_links` (links/vtu_official_links.csv) | `title`, `url`, `resource_type` | |
| `link_check_log` (links/link_check_log.csv) | `url`, `checked_on`, `status_code`, `note` | No source columns. |
| `projects` (projects/projects.csv) | `project_id`, `title`, `project_type`, `difficulty_level`, `min_semester`, `description`, `repo_url`, `licence` | `project_type` is `mini` or `major`. `repo_url` may be empty. |
| `project_skills` (projects/project_skills.csv) | `project_id`, `skill_id` | |
| `courses` (courses/courses.csv) | `course_id`, `skill_id`, `title`, `provider`, `url`, `duration_hours`, `cost`, `level`, `language` | `duration_hours` is a real number from the course page. The feasibility check uses it, so never guess it. |
| `exam_calendar` (calendar/exam_calendar.csv) | `event_id`, `branch_code`, `semester`, `event_type`, `start_date`, `end_date`, `description` | `event_type` is `internal`, `assignment` or `semester_exam`. `branch_code` may be `*`. Dates `YYYY-MM-DD`. |
| `assessment_rules` (calendar/assessment_rules.csv) | `rule_id`, `scheme_year`, `component`, `max_marks`, `note` | `component` is `internal`, `assignment` or `semester_exam`. Used to turn a raw score into a fraction. Without a rule the score is ignored, not guessed. |

Files that are not imported into the database: `jd_samples/jd_samples.csv` (`sample_id`, `role_title`, `jd_text`; used to test JD matching),
`copilot/test_questions.csv` (`question_id`, `question`, `expected_topic`), `simulation/parameters.csv`, and the research citations.
