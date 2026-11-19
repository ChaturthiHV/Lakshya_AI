# Academics contract

Owner: Disha. Generated from the FastAPI OpenAPI schema by the script in `docs/contracts/README.md`; regenerate it when an endpoint changes.
Field-level shapes are in `FRONTEND_NOTES.md` section 4 and in `http://localhost:8000/docs`.

## HTTP endpoints

| Method and path | Query parameters (`?` = optional) | JSON body | Success |
|---|---|---|---|
| GET `/attendance` | - | - | 200 |
| PUT `/attendance/{subject_id}` | subject_id | AttendanceIn | 200 |
| GET `/branches` | - | - | 200 |
| GET `/career-goals` | branch? | - | 200 |
| GET `/graph` | goal_id | - | 200 |
| GET `/skill-gap` | - | - | 200 |
| GET `/skill-gap/feasibility` | target_date | - | 200 |
| GET `/skills` | - | - | 200 |
| GET `/subjects` | - | - | 200 |
| PUT `/subjects/{subject_id}/inputs` | subject_id | SubjectInputsIn | 200 |

All routes except `/auth/register`, `/auth/login`, `/health` and `/jobs/daily` need `Authorization: Bearer <token>`.

## What other modules may call

`app/services/academics/public.py`: `branch_exists`, `goal_exists`, `skill_exists`, `get_skill_catalog`, `get_skill_names`, `get_goal_skills`, `get_subjects`, `get_attendance`, `get_attendance_alerts`, `get_skill_gap`, `check_feasibility`, `subject_code_exists`, `get_subject_skill_ids`

Other modules must go through this file. They must not import this module's models or other services.
