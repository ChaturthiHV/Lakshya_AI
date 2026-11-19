# Learning contract

Owner: Anagha. Generated from the FastAPI OpenAPI schema by the script in `docs/contracts/README.md`; regenerate it when an endpoint changes.
Field-level shapes are in `FRONTEND_NOTES.md` section 4 and in `http://localhost:8000/docs`.

## HTTP endpoints

| Method and path | Query parameters (`?` = optional) | JSON body | Success |
|---|---|---|---|
| POST `/copilot/chat` | - | ChatIn | 200 |
| GET `/copilot/history` | - | - | 200 |
| GET `/copilot/recovery` | - | - | 200 |
| GET `/courses` | skill_id?, level? | - | 200 |
| GET `/courses/suggestions` | fit? | - | 200 |
| GET `/projects` | level_match? | - | 200 |
| GET `/projects/recommended` | - | - | 200 |
| GET `/resources` | subject_code?, level_match? | - | 200 |
| GET `/resources/vtu` | - | - | 200 |

All routes except `/auth/register`, `/auth/login`, `/health` and `/jobs/daily` need `Authorization: Bearer <token>`.

## What other modules may call

`app/services/learning/public.py`: `get_link_for_task(db, student_level, subject_code=None, skill_id=None)`, `get_skill_durations(db, skill_ids)`

Other modules must go through this file. They must not import this module's models or other services.
