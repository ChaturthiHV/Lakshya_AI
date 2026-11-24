# Planning contract

Owner: Drishti (roadmap: Disha; rescheduling and the daily job: Chaturthi). Generated from the FastAPI OpenAPI schema by the script in `docs/contracts/README.md`; regenerate it when an endpoint changes.
Field-level shapes are in `FRONTEND_NOTES.md` section 4 and in `http://localhost:8000/docs`.

## HTTP endpoints

| Method and path | Query parameters (`?` = optional) | JSON body | Success |
|---|---|---|---|
| POST `/calendar/busy` | - | BusyIn | 200 |
| POST `/calendar/move-task` | - | MoveTaskIn | 200 |
| DELETE `/calendar/slot/{slot_id}` | slot_id | - | 204 |
| GET `/calendar/timeline` | date? | - | 200 |
| POST `/calendar/upload-timetable` | - | multipart file | 200 |
| POST `/checkin` | - | CheckinIn | 200 |
| GET `/progress` | - | - | 200 |
| GET `/reminders` | - | - | 200 |
| POST `/reminders/read-all` | - | - | 204 |
| POST `/reminders/{reminder_id}/read` | reminder_id | - | 204 |
| GET `/risk` | - | - | 200 |
| PUT `/roadmap/min-plan` | - | MinPlanIn | 204 |
| POST `/roadmap/regenerate` | - | - | 204 |
| GET `/roadmap/tasks/{task_id}/why` | task_id | - | 200 |
| GET `/roadmap/today` | - | - | 200 |
| GET `/roadmap/week` | start? | - | 200 |

All routes except `/auth/register`, `/auth/login`, `/health` and `/jobs/daily` need `Authorization: Bearer <token>`.

## What other modules may call

`app/services/planning/public.py`: `get_tasks_for_day`, `get_risk`, `get_completion_rate`, `invalidate_future_plan`, `set_min_plan`, `get_recent_missed`, `get_calendar_exam_date`, `get_max_marks`, `create_reminder`

Other modules must go through this file. They must not import this module's models or other services.
