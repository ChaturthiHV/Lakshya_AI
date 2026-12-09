"""AI day planner: how study time is split between academics and self-learning skills, day by day.

The numbers here are plain rules, not a language model, so the plan can never invent a time that does not exist.
Everything that could hurt a student is handled in the open:

* An internal test or exam pulls the whole plan towards academics. Skills fade out as the date comes closer and are
  paused for the last seven days (the week before an internal is subjects only), then return to the normal balance
  once it is over. Skill work that gets pushed out is moved to a later day and reported in `alerts`.
* Sleep, meals and the rest of the daily routine are never planned over or moved: only skill work is ever moved.
* Subjects that have a test coming up get the time, in proportion to how close the test is, how hard the subject is and
  how weak the student is in it. Other subjects wait until the test is over.
* A day is never filled to the brim: the student's own cap, long college days, unwell days and spare buffer are kept.
* The student's own tasks (and anything finished) are never replaced. Only tasks this planner made earlier are redone.

Pure functions only: the API layer collects the data and writes the tasks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Optional

from .scheduler import PlannerConfig, compute_subject_priority

CRUNCH_TYPES = {"internal test", "theory exam", "practical exam", "lab exam"}
MIN_SESSION = 25  # a study task shorter than this is not worth starting
MAX_ONE_SUBJECT_CRUNCH = 240  # the week of a test lets the subject with the test take a long task
MAX_ONE_SUBJECT = 150  # longest single task for one subject when there is more time than subjects
CRUNCH_PAUSE_SKILLS_DAYS = 7  # skills stop completely this close to a test: the week before an internal is subjects only
AI_PRIORITY = {"crunch": 6.9, "academic": 6.5, "skill": 4.5}  # below 7.0, so the student's own tasks always come first


@dataclass
class SubjectIn:
    id: int
    name: str
    code: str = ""
    priority: int = 5  # 1 (low) .. 10 (high), set by the college
    difficulty: str = "Medium"
    internal_marks: Optional[float] = None
    weak_topics: int = 0
    quiz_accuracy: Optional[float] = None
    modules: list[dict[str, Any]] = field(default_factory=list)  # {id, number, title, minutes}, in order
    done_module_ids: set[int] = field(default_factory=set)
    test_dates: list[str] = field(default_factory=list)  # internal tests and exams tied to this subject


@dataclass
class SkillIn:
    id: int
    title: str
    remaining_min: int
    days_left: int  # days the student has to finish it (from today)
    rank: int = 5
    why: Optional[str] = None  # shown on the task, e.g. "Gap for Data Analyst"
    daily_min: Optional[int] = None  # explicit minutes per day requested by student (e.g. courses/projects)
    hard_deadline: Optional[str] = None
    deadline_time: Optional[str] = None


@dataclass
class DayIn:
    day: date
    budget_min: int  # minutes of NEW study this day can take after the student's own tasks, cap and buffer
    skip_reason: Optional[str] = None


def _ceil5(n: float) -> int:
    return int(-(-n // 5) * 5)


def _floor5(n: float) -> int:
    return int(n // 5 * 5)


def days_to(target: str, today: date) -> Optional[int]:
    try:
        return (date.fromisoformat(str(target)[:10]) - today).days
    except ValueError:
        return None


def next_test(day: date, tests: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """The nearest internal test or exam on or after `day`: {date, title, days}."""
    best: Optional[dict[str, Any]] = None
    for t in tests:
        d = days_to(t["date"], day)
        if d is not None and d >= 0 and (best is None or d < best["days"]):
            best = {"date": t["date"], "title": t.get("title", "test"), "days": d}
    return best


def academic_share(d_exam: Optional[int], d_drive: Optional[int], cfg: Optional[PlannerConfig] = None) -> tuple[int, str]:
    """Academic % of the day's study time, and the mode. The rest is for skills."""
    cfg = cfg or PlannerConfig()
    if d_exam is not None and d_exam <= 3:
        return 100, "crunch"
    if d_exam is not None and d_exam <= CRUNCH_PAUSE_SKILLS_DAYS:
        return 100, "exam"  # the week before an internal: subjects only, skills wait
    if d_drive is not None and d_drive <= 3:
        return cfg.drive_academic_pct, "drive"  # a drive is days away and the next test is not close
    if d_exam is not None and d_exam <= 14:
        return 80, "exam_near"
    if d_drive is not None and d_drive <= 7:
        return cfg.drive_academic_pct, "drive"
    if d_exam is not None and d_exam <= 21:
        return 70, "exam_ahead"
    return cfg.normal_academic_pct, "normal"


def _reason(mode: str, test: Optional[dict[str, Any]], d_drive: Optional[int], academic_pct: int, has_skills: bool) -> str:
    when = _when(test["days"]) if test else ""
    if mode == "crunch":
        return f"{test['title']} {when}: every study minute goes to academics, skills are paused until it is over."
    if mode == "exam":
        return f"{test['title']} {when}: this is the revision week, so every study minute goes to subjects and skills wait until it is over."
    if mode == "exam_near":
        return f"{test['title']} {when}: academics lead, skills stay light."
    if mode == "exam_ahead":
        return f"{test['title']} {when}: more academics than usual, so the revision is not a rush."
    if mode == "drive":
        return f"A placement drive is in {d_drive} days and no test is close: study time is shared {academic_pct}/{100 - academic_pct}."
    return f"No test in the next three weeks: balanced {academic_pct}% academics" + (f" and {100 - academic_pct}% skills." if has_skills else ".")


def _when(days: int) -> str:
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"


def _split(minutes: int, session: int) -> list[int]:
    """Cut minutes into sessions of about `session`; the last piece is never tiny."""
    out: list[int] = []
    left = minutes
    while left >= MIN_SESSION:
        if left <= int(session * 1.5):
            out.append(_floor5(left))
            break
        out.append(session)
        left -= session
    return [m for m in out if m >= MIN_SESSION]


def _share_minutes(total: int, weights: list[float], cap: int) -> list[int]:
    """Split `total` minutes between subjects in proportion to `weights`; nobody gets more than `cap` (the rest goes to the others)."""
    out = [0] * len(weights)
    open_ = list(range(len(weights)))
    left = total
    while open_ and left >= MIN_SESSION:
        w = sum(weights[i] for i in open_)
        capped = [i for i in open_ if out[i] + left * weights[i] / w > cap]
        if not capped:
            for i in open_:
                out[i] += left * weights[i] / w
            left = 0
            break
        for i in capped:
            left -= cap - out[i]
            out[i] = cap
            open_.remove(i)
    return [_floor5(m) for m in out]


class _Syllabus:
    """Walks through a subject's pending chapters across the days, so each day continues where the last one stopped."""

    def __init__(self, sub: SubjectIn):
        self.queue = [dict(m, left=int(m.get("minutes", 240))) for m in sub.modules if m["id"] not in sub.done_module_ids]
        self.revisions = 0

    def next_module(self) -> Optional[dict[str, Any]]:
        return self.queue[0] if self.queue else None

    def spend(self, minutes: int) -> None:
        if self.queue:
            self.queue[0]["left"] -= minutes
            if self.queue[0]["left"] <= 0:
                self.queue.pop(0)


def build_plan(
    days: list[DayIn],
    subjects: list[SubjectIn],
    skills: list[SkillIn],
    tests: list[dict[str, Any]],
    drive_dates: list[str],
    today: date,
    session_min: int = 60,
    cfg: Optional[PlannerConfig] = None,
) -> dict[str, Any]:
    """Plan every day in `days`. `tests` are {date, title, subject_code?} for internal tests and exams."""
    cfg = cfg or PlannerConfig()
    session = max(30, min(int(session_min or 60), 90))
    skill_session = max(30, min(session, 75))
    walk = {s.id: _Syllabus(s) for s in subjects}
    left_skill = {k.id: int(k.remaining_min) for k in skills}
    plan_days: list[dict[str, Any]] = []
    notes: list[str] = []
    alerts: list[dict[str, Any]] = []
    last_subjects: set[int] = set()  # subjects that got time on the previous planned day: they sit out a turn when another one can take it
    pending_move: dict[int, dict[str, Any]] = {}  # skill id -> what is waiting to move because of a test or a full day
    if not subjects:
        notes.append("No subjects were found for your semester, so there is no academic plan. Check your profile.")
    if not tests:
        notes.append("I could not see any internal test or exam in your calendar, so I planned a normal balance. Upload your calendar and plan again, and I will concentrate on academics before each test.")
    if not skills:
        notes.append("You have no skill goal yet, so there is no self-learning in this plan. Add one under Settings and plan again.")

    for di in days:
        d_str = di.day.isoformat()
        entry: dict[str, Any] = {"date": d_str, "weekday": di.day.strftime("%a"), "tasks": [], "academic_min": 0, "skills_min": 0}
        test = next_test(di.day, tests)
        d_exam = test["days"] if test else None
        d_drive_vals = [d for d in (days_to(x, di.day) for x in drive_dates) if d is not None and d >= 0]
        d_drive = min(d_drive_vals) if d_drive_vals else None
        share, mode = academic_share(d_exam, d_drive, cfg)
        entry.update(mode=mode, academic_pct=share, reason=_reason(mode, test, d_drive, share, bool(skills)), test=test)

        offset = (di.day - today).days
        # skill minutes this day would normally take (before any test or full day pushes them out)
        want = {
            k.id: _floor5(min(
                left_skill[k.id],
                max(
                    k.daily_min or 0,
                    skill_session,
                    _ceil5(left_skill[k.id] / max(1, k.days_left - offset)),
                ),
            ))
            for k in skills if left_skill[k.id] >= MIN_SESSION
        }

        def _note_moved(reason: str) -> None:
            nxt = (di.day + timedelta(days=1)).isoformat()
            for k in skills:
                if k.id in want and want[k.id] >= MIN_SESSION:
                    got = sum(t["minutes"] for t in entry["tasks"] if t["kind"] == "learning" and t["target_id"] == k.id)
                    short = want[k.id] - got
                    if short >= MIN_SESSION:
                        entry.setdefault("moved_to_next_day", []).append({"title": k.title, "minutes": short, "to": nxt, "reason": reason})
                        pending_move[k.id] = {"title": k.title, "minutes": short, "from": d_str, "to": nxt, "reason": reason}

        if di.skip_reason:
            entry.update(skip_reason=di.skip_reason, budget_min=0)
            _note_moved(di.skip_reason)
            plan_days.append(entry)
            continue
        budget = _floor5(max(0, di.budget_min))
        entry["budget_min"] = budget
        if budget < MIN_SESSION:
            entry["skip_reason"] = "This day is already full, so nothing was added."
            _note_moved("this day is already full")
            plan_days.append(entry)
            continue

        # how the budget splits between the two sides

        def _skill_cap(k: SkillIn) -> int:  # the most a skill goal can sensibly take today
            pace = _ceil5(k.remaining_min / max(1, k.days_left - offset) * 1.5)
            return min(left_skill[k.id], max(k.daily_min or 0, skill_session, pace))

        if skills and share < 100:
            default_skill_share = _floor5(budget * (100 - share) / 100)
            committed_daily = sum(min(left_skill[k.id], k.daily_min) for k in skills if k.daily_min and left_skill[k.id] >= MIN_SESSION)
            if committed_daily > 0 and mode in ("normal", "drive"):
                # Honor the student's chosen daily hours on normal/drive days while leaving room for core study
                desired_skills = min(budget, max(default_skill_share, _floor5(committed_daily)))
                skills_min = min(desired_skills, sum(_skill_cap(k) for k in skills))
                academic_min = min(budget - skills_min, _floor5(budget * share / 100) if budget - skills_min > 0 else 0)
            else:
                skills_min = min(default_skill_share, sum(_skill_cap(k) for k in skills))
                # near a test, whatever skills do not use goes back to academics; on a normal day it stays free time
                academic_min = budget - skills_min if share >= 80 else _floor5(budget * share / 100)
        elif skills:
            skills_min, academic_min = 0, budget
        else:
            skills_min, academic_min = 0, (budget if share >= 90 else _floor5(budget * 0.75))  # no skills: keep the rest as free time

        # ---- academics: split between subjects by how much each one needs today ----
        if academic_min >= MIN_SESSION and subjects:
            weights: dict[int, float] = {}
            subj_test: dict[int, Optional[int]] = {}
            linked = any(s.test_dates for s in subjects)
            for s in subjects:
                nxt = next_test(di.day, [{"date": x, "title": s.name} for x in s.test_dates])
                subj_test[s.id] = nxt["days"] if nxt else None
                base = compute_subject_priority(
                    s.difficulty, s.internal_marks, nxt["date"] if nxt else None, len(s.modules),
                    len([m for m in s.modules if m["id"] in s.done_module_ids]), s.weak_topics, s.quiz_accuracy, ref_date=di.day, cfg=cfg,
                )
                w = 1.0 + base + s.priority * 0.4
                if mode in ("crunch", "exam") and linked:
                    sd = subj_test[s.id]
                    if sd is not None and sd <= 3:
                        w *= 3.0
                    elif sd is not None and sd <= 7:
                        w *= 2.0
                    else:
                        w *= 0.4  # no test soon in this subject: it waits until the test is over
                weights[s.id] = w
            by_id = {s.id: s for s in subjects}
            # One task per subject per day: the same subject never appears twice. When there is more time than subjects,
            # each subject's task gets longer instead (up to MAX_ONE_SUBJECT minutes).
            pieces = _split(academic_min, session)
            n = min(len(pieces), len(subjects))
            if len(pieces) > n:
                pieces = [-1] * n  # sized below in proportion to how much each subject needs
            # subjects that studied yesterday step back a little so the day does not look like the one before
            ranked = sorted(weights, key=lambda i: -(weights[i] * (0.7 if i in last_subjects and mode not in ("crunch", "exam") else 1.0)))
            today_subjects: set[int] = set()
            chosen = ranked[: len(pieces)]
            if pieces and pieces[0] == -1:
                pieces = _share_minutes(academic_min, [weights[i] for i in chosen], MAX_ONE_SUBJECT_CRUNCH if mode in ("crunch", "exam") else MAX_ONE_SUBJECT)
                chosen = [i for i, m in zip(chosen, pieces) if m >= MIN_SESSION]
                pieces = [m for m in pieces if m >= MIN_SESSION]
            today_subjects: set[int] = set()
            for mins, sid in zip(pieces, chosen):
                s = by_id[sid]
                today_subjects.add(sid)
                sd = subj_test[sid]
                pressing = mode in ("crunch", "exam") and sd is not None and sd <= 7
                w_ = walk[sid]
                mod = w_.next_module()
                if sd == 0 and pressing:
                    title, module_id = f"Last look before the test: {s.name}", None
                elif mod is None or (pressing and sd is not None and sd <= 3):
                    w_.revisions += 1
                    title = f"Practice questions: {s.name}" if w_.revisions % 2 == 0 else f"Revise {s.name}"
                    module_id = None
                else:
                    title = f"{s.name}: {mod['title']}"
                    module_id = mod["id"]
                    w_.spend(mins)
                why = f"{s.name} test {_when(sd)}" if pressing and sd is not None else f"Priority {s.priority}/10"
                entry["tasks"].append({
                    "title": title[:200], "kind": "academic", "minutes": mins, "subject_id": sid, "module_id": module_id, "target_id": None,
                    "priority_score": AI_PRIORITY["crunch"] if pressing else AI_PRIORITY["academic"], "why": why,
                })
                entry["academic_min"] += mins
            last_subjects = today_subjects

        # ---- skills: the goals that need the most time per day ----
        if skills_min >= MIN_SESSION:
            need = {k.id: left_skill[k.id] / max(1, k.days_left - offset) * (1 + (k.rank - 5) * 0.05) for k in skills if left_skill[k.id] > 0}
            order = sorted(need, key=lambda i: -need[i])
            by_sk = {k.id: k for k in skills}
            remaining_today = skills_min
            for kid in order:
                if remaining_today < MIN_SESSION:
                    break
                k = by_sk[kid]
                mins = _floor5(min(remaining_today, _skill_cap(k)))
                if mins < MIN_SESSION:
                    continue
                left_skill[kid] -= mins
                remaining_today -= mins
                dl_note = f" · deadline {k.hard_deadline}" + (f" {k.deadline_time}" if k.deadline_time else "") if k.hard_deadline else ""
                default_why = f"{k.daily_min // 60}h{(f' {k.daily_min % 60}m' if k.daily_min % 60 else '')}/day{dl_note}" if k.daily_min else f"about {_ceil5(k.remaining_min / max(1, k.days_left))} min a day finishes it in time{dl_note}"
                entry["tasks"].append({
                    "title": k.title[:200], "kind": "learning", "minutes": mins, "subject_id": None, "module_id": None, "target_id": kid,
                    "priority_score": AI_PRIORITY["skill"], "why": (f"{k.why}{dl_note}" if k.why else default_why),
                    "hard_deadline": k.hard_deadline,
                })
                entry["skills_min"] += mins
        if skills and want:
            if share >= 100:
                _note_moved(f"{test['title']} is on {test['date']}, so only subjects are planned until it is over" if test else "subjects come first")
            else:
                _note_moved("there was not enough free time left today")
        plan_days.append(entry)

    # one alert per day on which skill work moved; a run of paused days reads as one message
    run: Optional[dict[str, Any]] = None
    for d in plan_days:
        moved = d.get("moved_to_next_day") or []
        if not moved:
            if run:
                alerts.append(run)
                run = None
            continue
        names = sorted({m["title"] for m in moved})
        reason = moved[0]["reason"]
        if run and run["reason"] == reason and run["to_date"] == d["date"]:
            run.update(to_date=moved[0]["to"], through=d["date"], titles=sorted(set(run["titles"]) | set(names)), minutes=run["minutes"] + sum(m["minutes"] for m in moved))
        else:
            if run:
                alerts.append(run)
            run = {"type": "skill_moved", "from_date": d["date"], "through": d["date"], "to_date": moved[0]["to"], "titles": names, "minutes": sum(m["minutes"] for m in moved), "reason": reason}
    if run:
        alerts.append(run)
    for a in alerts:
        what = ", ".join(a["titles"][:3]) + (f" and {len(a['titles']) - 3} more" if len(a["titles"]) > 3 else "")
        span = f"on {a['from_date']}" if a["from_date"] == a["through"] else f"from {a['from_date']} to {a['through']}"
        a["message"] = f"Skill time moved to the next day {span}: {what} ({a['minutes']} min), because {a['reason']}. It continues from {a['to_date']}."

    total_a = sum(d["academic_min"] for d in plan_days)
    total_s = sum(d["skills_min"] for d in plan_days)
    for d in plan_days:
        t = d["academic_min"] + d["skills_min"]
        d["academic_pct_actual"] = round(d["academic_min"] * 100 / t) if t else None
    return {
        "days": plan_days,
        "notes": notes,
        "alerts": alerts,
        "totals": {
            "academic_min": total_a,
            "skills_min": total_s,
            "academic_pct": round(total_a * 100 / (total_a + total_s)) if total_a + total_s else None,
            "tasks": sum(len(d["tasks"]) for d in plan_days),
        },
    }
