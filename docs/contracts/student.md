# Student contract

Owner: Chaturthi. Generated from the FastAPI OpenAPI schema by the script in `docs/contracts/README.md`; regenerate it when an endpoint changes.
Field-level shapes are in `FRONTEND_NOTES.md` section 4 and in `http://localhost:8000/docs`.

## HTTP endpoints

| Method and path | Query parameters (`?` = optional) | JSON body | Success |
|---|---|---|---|
| POST `/admin/import` | dataset | multipart file | 200 |
| GET `/admin/import/datasets` | - | - | 200 |
| POST `/admin/import/dry-run` | dataset | multipart file | 200 |
| GET `/assessment/attempts` | - | - | 200 |
| GET `/assessment/quiz` | goal_id | - | 200 |
| POST `/assessment/submit` | - | SubmitIn | 200 |
| POST `/auth/login` | - | LoginIn | 200 |
| POST `/auth/logout` | - | - | 204 |
| GET `/auth/me` | - | - | 200 |
| POST `/auth/register` | - | RegisterIn | 201 |
| GET `/colleges` | - | - | 200 |
| GET `/consent` | - | - | 200 |
| POST `/consent` | - | ConsentIn | 204 |
| GET `/dashboard` | - | - | 200 |
| POST `/jd/analyze` | - | AnalyzeIn | 200 |
| POST `/jd/save` | - | SaveIn | 200 |
| GET `/jd/{analysis_id}/role-gap` | analysis_id | - | 200 |
| POST `/jobs/daily` | x-job-secret? | - | 200 |
| GET `/profile` | - | - | 200 |
| PUT `/profile` | - | ProfileIn | 200 |
| GET `/profile/skill-levels` | - | - | 200 |

All routes except `/auth/register`, `/auth/login`, `/health` and `/jobs/daily` need `Authorization: Bearer <token>`.

## What other modules may call

`app/services/student/public.py`: `get_profile`, `get_skill_levels`, `list_active_student_ids`, `get_user`

Other modules must go through this file. They must not import this module's models or other services.
