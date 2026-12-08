"""AI Calendar Advisor: analyzes ALL student problems (academics, career/drives, sleep/routine, health, clashes, overload)
and suggests concrete calendar & schedule improvements with one-click actions.

Never sends PII (name, email, user_id, USN) to the AI — pseudonym ID and anonymized metrics only.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..models import (
    AICache,
    CalendarEvent,
    CareerGoal,
    DailyRoutineProfile,
    Drive,
    GoalSkillReq,
    LifeEvent,
    Module,
    PerDayOverride,
    Skill,
    StudentDriveRegistration,
    StudentProfile,
    StudentSkillState,
    StudentSubjectState,
    StudyPreference,
    Subject,
    TaskItem,
    TimetableException,
    TimetableSlot,
    User,
)
from .ai_service import AI_LABEL, _call_llm_rest, _clean_readable_text, _parse_json_loose, sanitize_ai_payload
from .graph_matching import KNOWN_LEVEL_THRESHOLD
from .scheduler import (
    build_day_layers,
    compute_balance_and_clash,
    compute_estimate_correction,
    days_until,
    fill_free_slots_with_tasks,
    hhmm_to_min,
    routine_kind_for,
    today_ist,
)
from .student_dates import CIE_TYPES, EXAM_TYPES, student_academic_events, upcoming


def _hm_sleep_duration(wake_time: str, sleep_time: str) -> float:
    w = hhmm_to_min(wake_time)
    s = hhmm_to_min(sleep_time)
    if s < 240:  # 00:00..03:59 (after midnight)
        mins = max(0, w - s)
    elif s > w:
        mins = (1440 - s) + w
    else:
        mins = 0
    return round(mins / 60.0, 1)


def collect_student_problems(db: Session, user: User, prof: StudentProfile) -> dict[str, Any]:
    """Build an anonymized problem & calendar audit across academics, career, routine, sleep, health, and workload."""
    today = today_ist()
    today_iso = today.isoformat()

    sp = db.query(StudyPreference).filter(StudyPreference.user_id == user.id).first()
    max_hours = float(sp.max_study_hours_per_day if sp else 4.5)
    buffer_mins = int(sp.buffer_minutes if sp else 30)
    best_time = str(sp.best_study_time if sp else "evening")
    commute_rev = bool(sp.commute_revision if sp else True)
    min_plan = bool(sp.minimum_plan_mode if sp else False)

    # Routine & sleep check
    routines = {
        r.profile_kind: r
        for r in db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == user.id).all()
    }
    college_r = routines.get("college_day")
    sleep_hours = _hm_sleep_duration(college_r.wake_time, college_r.sleep_time) if college_r else None
    late_bedtime = bool(college_r and hhmm_to_min(college_r.sleep_time) < 240)
    commute_mins = (int(college_r.travel_to_mins) + int(college_r.travel_from_mins)) if college_r else 0
    has_free_time_block = bool(college_r and int(college_r.free_time_mins or 0) > 0)

    # Subjects, marks, weak topics, pending modules
    q_sub = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published")  # noqa: E712
    if prof.scheme_id:
        q_sub = q_sub.filter(Subject.scheme_id == prof.scheme_id)
    if prof.branch_id:
        q_sub = q_sub.filter(Subject.branch_id == prof.branch_id)
    if prof.semester:
        q_sub = q_sub.filter(Subject.semester == prof.semester)
    subs = q_sub.all()
    electives = set(prof.elective_subject_ids or [])
    my_subs = [s for s in subs if not s.is_elective or s.id in electives]
    states = {st.subject_id: st for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()}

    weak_subjects: list[dict[str, Any]] = []
    for sub in my_subs:
        st = states.get(sub.id)
        mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").all()  # noqa: E712
        done = set(st.completed_module_ids if st else [])
        pending_mods = [m for m in mods if m.id not in done]
        diff = st.difficulty if st else "Medium"
        marks = st.internal_marks if st else None
        quiz_acc = st.quiz_accuracy if st else None
        weak_topics = list(st.weak_topics or []) if st else []
        exam_d = st.exam_date if (st and st.exam_date) else sub.exam_date
        d_left = days_until(exam_d, today) if exam_d else None

        risk_reasons = []
        if diff == "Hard":
            risk_reasons.append("marked Hard")
        if marks is not None and marks < 65:
            risk_reasons.append(f"internals {marks}%")
        if quiz_acc is not None and quiz_acc < 65:
            risk_reasons.append(f"quiz accuracy {quiz_acc}%")
        if weak_topics:
            risk_reasons.append(f"{len(weak_topics)} weak topic(s): {', '.join(weak_topics[:2])}")
        if d_left is not None and 0 <= d_left <= 21 and pending_mods:
            risk_reasons.append(f"{len(pending_mods)} module(s) pending with test in {d_left}d")

        if risk_reasons:
            weak_subjects.append({
                "subject_id": sub.id,
                "code": sub.code,
                "name": sub.name,
                "days_to_exam": d_left,
                "pending_modules": len(pending_mods),
                "reasons": risk_reasons,
            })

    # Calendar events & exams / drives clash
    my_events = student_academic_events(db, user.id)
    exam_dates = [e["date"] for e in my_events if e["event_type"] in (EXAM_TYPES | CIE_TYPES)]
    upcoming_exams = upcoming(my_events, today, EXAM_TYPES | CIE_TYPES)[:5]
    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()  # noqa: E712
    regs = {r.drive_id for r in db.query(StudentDriveRegistration).filter(StudentDriveRegistration.user_id == user.id).all()}
    relevant_drives = [d for d in drives if not regs or d.id in regs]
    drive_dates = [d.drive_date for d in relevant_drives if d.drive_date]
    balance = compute_balance_and_clash(exam_dates, drive_dates, ref_date=today)

    ineligible_drives = []
    for d in relevant_drives:
        reasons = []
        if d.min_cgpa is not None and prof.cgpa is not None and prof.cgpa < d.min_cgpa:
            reasons.append(f"CGPA {prof.cgpa} < {d.min_cgpa}")
        if d.max_backlogs is not None and prof.backlogs is not None and prof.backlogs > d.max_backlogs:
            reasons.append(f"backlogs {prof.backlogs} > {d.max_backlogs}")
        if reasons:
            ineligible_drives.append({"company": d.company_name, "role": d.role, "reasons": reasons})

    # Career skill gaps
    skill_gaps: list[str] = []
    if prof.career_goal_id:
        verified = {s.skill_id: (s.verified_level if s.verified_level is not None else s.claimed_level) for s in db.query(StudentSkillState).filter(StudentSkillState.user_id == user.id).all()}
        reqs = db.query(GoalSkillReq).filter(GoalSkillReq.goal_id == prof.career_goal_id, GoalSkillReq.is_deleted == False).all()  # noqa: E712
        for r in reqs:
            if verified.get(r.skill_id, 0) < min(KNOWN_LEVEL_THRESHOLD, r.required_level):
                sk = db.get(Skill, r.skill_id)
                if sk:
                    skill_gaps.append(sk.name)

    # Tasks: overdue, missed, estimate overrun, next 7 days overload
    all_tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id).all()
    overdue_tasks = [t for t in all_tasks if t.scheduled_date < today_iso and t.status in ("pending", "partial")]
    missed_tasks = [t for t in all_tasks if t.status == "missed"]
    completed_with_actual = [t for t in all_tasks if t.actual_minutes is not None]
    overrun_factor = (
        compute_estimate_correction(
            [t.duration_minutes for t in completed_with_actual],
            [t.actual_minutes or t.duration_minutes for t in completed_with_actual],
        )
        if completed_with_actual
        else 1.0
    )

    # Life events & 7-day overload check
    life_events = [
        {"id": l.id, "title": l.title, "kind": l.kind, "start_date": l.start_date, "end_date": l.end_date, "start_time": l.start_time, "end_time": l.end_time}
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user.id).all()
    ]
    unwell_events = [l for l in life_events if l["kind"] == "unwell" and l["end_date"] >= today_iso]
    cal_rows = [
        {"id": ev.id, "scope": ev.scope, "title": ev.title, "event_type": ev.event_type, "start_date": ev.start_date, "end_date": ev.end_date}
        for ev in db.query(CalendarEvent).filter(CalendarEvent.is_deleted == False, CalendarEvent.status == "Published").all()  # noqa: E712
        if (ev.scope == "student" and ev.user_id == user.id) or (ev.scope == "college" and (prof.college_id is None or ev.college_id == prof.college_id))
    ]
    stu_slots = db.query(TimetableSlot).filter(TimetableSlot.scope == "student", TimetableSlot.user_id == user.id, TimetableSlot.is_deleted == False).all()  # noqa: E712
    sec_slots = [] if stu_slots else db.query(TimetableSlot).filter(TimetableSlot.scope == "section", TimetableSlot.is_deleted == False, TimetableSlot.status == "Published").all()  # noqa: E712
    classes = [{"day_of_week": s.day_of_week, "start_time": s.start_time, "end_time": s.end_time, "label": s.label} for s in (stu_slots or sec_slots)]
    excs = [{"date_str": x.date_str, "action": x.action, "start_time": x.start_time, "end_time": x.end_time, "label": x.label} for x in db.query(TimetableException).filter(TimetableException.user_id == user.id).all()]

    overloaded_days: list[dict[str, Any]] = []
    light_days: list[dict[str, Any]] = []
    for i in range(7):
        d = today + timedelta(days=i)
        ds = d.isoformat()
        kind = routine_kind_for(d, cal_rows)
        r_obj = routines.get(kind)
        rt = (
            {
                "saved": True, "wake_time": r_obj.wake_time, "sleep_time": r_obj.sleep_time,
                "bath_get_ready_start": r_obj.bath_get_ready_start, "bath_get_ready_mins": r_obj.bath_get_ready_mins,
                "breakfast_time": r_obj.breakfast_time, "breakfast_mins": r_obj.breakfast_mins,
                "leave_home_time": r_obj.leave_home_time, "travel_to_mins": r_obj.travel_to_mins,
                "lunch_time": r_obj.lunch_time, "lunch_mins": r_obj.lunch_mins,
                "travel_from_mins": r_obj.travel_from_mins, "snacks_time": r_obj.snacks_time, "snacks_mins": r_obj.snacks_mins,
                "dinner_time": r_obj.dinner_time, "dinner_mins": r_obj.dinner_mins,
                "back_home_time": r_obj.back_home_time, "free_time_start": r_obj.free_time_start, "free_time_mins": r_obj.free_time_mins,
            }
            if r_obj
            else {"saved": False}
        )
        ov_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == ds).first()
        day_info = build_day_layers(d, rt, classes, cal_rows, life_events, [x for x in excs if x["date_str"] == ds], ov_row.overrides if ov_row else None, bare=not rt["saved"])
        day_tasks = [
            {
                "id": t.id, "title": t.title, "kind": t.kind, "scheduled_date": t.scheduled_date,
                "start_time": t.start_time, "end_time": t.end_time, "duration_minutes": t.duration_minutes,
                "status": t.status, "pinned": t.pinned, "fixed": bool(t.fixed), "priority_score": t.priority_score,
            }
            for t in all_tasks if t.scheduled_date == ds
        ]
        filled = fill_free_slots_with_tasks(day_info, day_tasks, max_study_hours=max_hours, buffer_minutes=buffer_mins, best_time=best_time, minimum_plan_mode=min_plan)
        if filled["overload_warning"] or filled["unplaced_tasks"]:
            overloaded_days.append({
                "date": ds,
                "unplaced_count": len(filled["unplaced_tasks"]),
                "free_minutes": day_info["total_free_minutes"],
            })
        elif day_info["total_free_minutes"] >= 180 and not any(u["start_date"] <= ds <= u["end_date"] for u in unwell_events):
            light_days.append({"date": ds, "free_minutes": day_info["total_free_minutes"]})

    # Build structured problems list
    problems: list[dict[str, Any]] = []
    if not routines:
        problems.append({
            "id": "no_routine", "category": "schedule", "severity": "medium",
            "title": "Daily routine not set yet",
            "detail": "Sleep, meals and travel are not saved, so study slots cannot guard your rest.",
        })
    if sleep_hours is not None and sleep_hours < 6.5:
        problems.append({
            "id": "low_sleep", "category": "health", "severity": "high",
            "title": f"Only {sleep_hours}h sleep on college nights" + (" (late bedtime)" if late_bedtime else ""),
            "detail": f"Sleeping at {college_r.sleep_time} and waking at {college_r.wake_time} leaves under 6.5 hours of rest.",
        })
    if college_r and not has_free_time_block:
        problems.append({
            "id": "no_relax", "category": "health", "severity": "low",
            "title": "No daily relax / free time protected",
            "detail": "Zero minutes are reserved for personal downtime in your routine.",
        })
    if commute_mins >= 90 and not commute_rev:
        problems.append({
            "id": "long_commute", "category": "schedule", "severity": "medium",
            "title": f"{commute_mins} min daily travel unused",
            "detail": "Long daily commute can handle light flashcard revision while saving evening energy.",
        })
    if unwell_events:
        problems.append({
            "id": "unwell", "category": "health", "severity": "high",
            "title": f"Low-energy / unwell marked ({unwell_events[0]['title']})",
            "detail": "Keep workload light and shift heavy study blocks to recovery days.",
        })
    if overloaded_days:
        problems.append({
            "id": "overload", "category": "schedule", "severity": "high",
            "title": f"{len(overloaded_days)} overloaded day(s) this week",
            "detail": "Tasks exceed available study hours or collide with fixed routine/classes.",
        })
    if overdue_tasks or missed_tasks:
        problems.append({
            "id": "overdue_missed", "category": "academic", "severity": "high",
            "title": f"{len(overdue_tasks)} overdue & {len(missed_tasks)} missed task(s)",
            "detail": "Unfinished tasks are piling up and need to be moved or trimmed.",
        })
    if overrun_factor >= 1.2:
        problems.append({
            "id": "time_overrun", "category": "schedule", "severity": "medium",
            "title": f"Tasks take ~{overrun_factor}x longer than estimated",
            "detail": "Historical check-ins show planned durations underestimate real effort.",
        })
    if weak_subjects:
        top_w = weak_subjects[0]
        problems.append({
            "id": "weak_subjects", "category": "academic", "severity": "high",
            "title": f"{len(weak_subjects)} high-risk subject(s) (e.g. {top_w['name']})",
            "detail": f"{top_w['name']}: {'; '.join(top_w['reasons'])}.",
        })
    if balance.get("clash_warning"):
        problems.append({
            "id": "exam_drive_clash", "category": "career", "severity": "high",
            "title": "Exam and placement drive clash week",
            "detail": balance["note"],
        })
    if prof.backlogs and prof.backlogs > 0:
        problems.append({
            "id": "backlogs", "category": "academic", "severity": "high",
            "title": f"{prof.backlogs} active backlog(s) affecting drive eligibility",
            "detail": "Prioritize clearing backlog subjects alongside core interview skills.",
        })
    if ineligible_drives:
        problems.append({
            "id": "drive_cutoff", "category": "career", "severity": "medium",
            "title": f"Cutoff gap on {len(ineligible_drives)} campus drive(s)",
            "detail": f"{ineligible_drives[0]['company']}: {', '.join(ineligible_drives[0]['reasons'])}.",
        })
    if skill_gaps:
        problems.append({
            "id": "skill_gaps", "category": "career", "severity": "medium",
            "title": f"{len(skill_gaps)} career skill gap(s): {', '.join(skill_gaps[:3])}",
            "detail": "Short skill sprints between classes or on light weekends close these gaps.",
        })
    if not my_events:
        problems.append({
            "id": "no_calendar", "category": "academic", "severity": "low",
            "title": "Academic calendar not uploaded yet",
            "detail": "Adding CIE, submission and holiday dates lets the planner balance exam weeks automatically.",
        })

    return {
        "pseudonym_id": user.pseudonym_id,
        "today": today_iso,
        "sleep_hours": sleep_hours,
        "late_bedtime": late_bedtime,
        "wake_time": college_r.wake_time if college_r else None,
        "sleep_time": college_r.sleep_time if college_r else None,
        "commute_mins": commute_mins,
        "commute_revision": commute_rev,
        "has_free_time_block": has_free_time_block,
        "max_study_hours_per_day": max_hours,
        "minimum_plan_mode": min_plan,
        "overrun_factor": overrun_factor,
        "backlogs": prof.backlogs,
        "balance": balance,
        "weak_subjects": weak_subjects[:4],
        "upcoming_exams": upcoming_exams[:4],
        "skill_gaps": skill_gaps[:5],
        "overdue_count": len(overdue_tasks),
        "missed_count": len(missed_tasks),
        "overloaded_days": overloaded_days,
        "light_days": light_days[:4],
        "unwell_events": unwell_events,
        "problems": problems,
    }


def _fallback_suggestions(ctx: dict[str, Any]) -> dict[str, Any]:
    """Deterministic actionable calendar suggestions covering all detected problems."""
    suggestions: list[dict[str, Any]] = []

    if ctx["late_bedtime"] and ctx["sleep_hours"] is not None and ctx["sleep_hours"] < 7.0:
        suggestions.append({
            "id": "sug_late_sleep",
            "title": "Protect 7 hours of sleep after late-night study",
            "category": "health",
            "severity": "high",
            "reason": f"You sleep at {ctx['sleep_time']} and wake at {ctx['wake_time']} ({ctx['sleep_hours']}h). Shifting morning wake-up by 45 min prevents burnout while letting evening tasks continue till {ctx['sleep_time']}.",
            "action_label": "Shift wake-up +45 min",
            "action_type": "shift_wake_later",
            "action_payload": {"delta_minutes": 45},
        })

    if ctx["weak_subjects"]:
        ws = ctx["weak_subjects"][0]
        suggestions.append({
            "id": f"sug_weak_{ws['subject_id']}",
            "title": f"Book focused revision for {ws['name']}",
            "category": "academic",
            "severity": "high",
            "reason": f"{ws['name']} has risk factors ({'; '.join(ws['reasons'])}). Adding a dedicated 60-min slot on a light day strengthens weak topics before the test.",
            "action_label": f"Add 60m {ws['code']} revision",
            "action_type": "schedule_weak_subject",
            "action_payload": {"subject_id": ws["subject_id"], "title": f"Focused revision: {ws['name']}", "minutes": 60},
        })

    if ctx["overloaded_days"] or ctx["overdue_count"] > 0:
        target_day = ctx["light_days"][0]["date"] if ctx["light_days"] else None
        suggestions.append({
            "id": "sug_rebalance_overload",
            "title": "Move overflow & overdue tasks to lighter days",
            "category": "schedule",
            "severity": "high",
            "reason": f"You have {len(ctx['overloaded_days'])} overloaded day(s) and {ctx['overdue_count']} overdue task(s). Cascading unplaced flexible tasks" + (f" into {target_day}" if target_day else " across the week") + " keeps daily limits safe.",
            "action_label": "Rebalance overflow tasks",
            "action_type": "rebalance_overflow",
            "action_payload": {"to_date": target_day},
        })

    if ctx["unwell_events"] or (ctx["balance"].get("clash_warning") and not ctx["minimum_plan_mode"]):
        suggestions.append({
            "id": "sug_min_mode",
            "title": "Switch temporarily to lighter 2h/day recovery mode",
            "category": "health",
            "severity": "high",
            "reason": "With unwell days or an exam-drive clash week active, capping daily study at 2 hours protects focus and prevents skipped tasks.",
            "action_label": "Enable minimum plan mode",
            "action_type": "enable_minimum_plan",
            "action_payload": {"enabled": True},
        })

    if ctx["commute_mins"] >= 90 and not ctx["commute_revision"]:
        suggestions.append({
            "id": "sug_commute",
            "title": "Use commute for light audio/flashcard revision",
            "category": "schedule",
            "severity": "medium",
            "reason": f"Your {ctx['commute_mins']} min daily travel is currently idle. Enabling commute revision reduces late-night study load.",
            "action_label": "Enable commute revision",
            "action_type": "enable_commute_revision",
            "action_payload": {},
        })

    if ctx["wake_time"] and not ctx["has_free_time_block"]:
        suggestions.append({
            "id": "sug_free_time",
            "title": "Protect 30 min daily break / relax block",
            "category": "health",
            "severity": "low",
            "reason": "Adding a 30-min protected Free time block stops the planner from packing your entire evening.",
            "action_label": "Protect 30m relax time",
            "action_type": "protect_free_time",
            "action_payload": {"minutes": 30},
        })

    if ctx["overrun_factor"] >= 1.2:
        suggestions.append({
            "id": "sug_buffer",
            "title": "Increase daily buffer to 45 min for realistic pacing",
            "category": "schedule",
            "severity": "medium",
            "reason": f"Your completed tasks average {ctx['overrun_factor']}x planned duration. A larger buffer stops ripple delays when one session runs long.",
            "action_label": "Set 45m daily buffer",
            "action_type": "set_buffer_minutes",
            "action_payload": {"buffer_minutes": 45},
        })

    if not suggestions:
        suggestions.append({
            "id": "sug_replan",
            "title": "Refresh weekly AI schedule around your upcoming calendar",
            "category": "schedule",
            "severity": "low",
            "reason": "Your schedule looks balanced. Refreshing the 7-day plan keeps subject priorities aligned with the latest exam and drive dates.",
            "action_label": "Refresh 7-day plan",
            "action_type": "refresh_auto_plan",
            "action_payload": {"days": 7},
        })

    prob_count = len(ctx["problems"])
    summary = (
        f"Detected {prob_count} factor(s) affecting your calendar"
        + (f" — including {ctx['weak_subjects'][0]['name']} risk" if ctx["weak_subjects"] else "")
        + (f", {ctx['sleep_hours']}h sleep" if ctx["sleep_hours"] is not None and ctx["sleep_hours"] < 7 else "")
        + (f", {len(ctx['overloaded_days'])} tight day(s)" if ctx["overloaded_days"] else "")
        + ". Apply any suggestion below to improve your calendar."
    ) if prob_count else "Your calendar and routine look well balanced right now."

    return {
        "summary": summary,
        "problems": ctx["problems"],
        "suggestions": suggestions[:6],
        "label": AI_LABEL,
        "ai_used": False,
    }


async def generate_calendar_suggestions(
    db: Session,
    user: User,
    prof: StudentProfile,
    ai_enabled: bool = True,
    fast: bool = False,
    refresh: bool = False,
) -> dict[str, Any]:
    """Use Gemini (pseudonym-only) to suggest a better calendar considering ALL student problems,
    paired with executable one-click fixes from our deterministic analyzer.

    When fast=True (used on initial /calendar page load), returns fresh cache immediately or falls
    back to instant deterministic analysis instead of blocking the page on a live Gemini call.
    """
    ctx = collect_student_problems(db, user, prof)
    base = _fallback_suggestions(ctx)

    cache_key = f"cal_adv:{user.pseudonym_id}:{today_ist().isoformat()}"
    now_utc = datetime.now(timezone.utc)
    if not refresh:
        cached = db.query(AICache).filter(AICache.cache_key == cache_key).first()
        if cached and cached.expires_at:
            exp = cached.expires_at if cached.expires_at.tzinfo else cached.expires_at.replace(tzinfo=timezone.utc)
            if exp > now_utc and isinstance(cached.payload, dict):
                return cached.payload

    if fast or not ai_enabled or os.getenv("PYTEST_CURRENT_TEST"):
        return base

    safe_ctx = sanitize_ai_payload({
        "pseudonym_id": ctx["pseudonym_id"],
        "today": ctx["today"],
        "sleep_hours": ctx["sleep_hours"],
        "sleep_time": ctx["sleep_time"],
        "wake_time": ctx["wake_time"],
        "late_bedtime": ctx["late_bedtime"],
        "commute_mins": ctx["commute_mins"],
        "overrun_factor": ctx["overrun_factor"],
        "backlogs": ctx["backlogs"],
        "balance": ctx["balance"],
        "weak_subjects": ctx["weak_subjects"],
        "upcoming_exams": ctx["upcoming_exams"],
        "skill_gaps": ctx["skill_gaps"],
        "overdue_count": ctx["overdue_count"],
        "missed_count": ctx["missed_count"],
        "overloaded_days": ctx["overloaded_days"],
        "light_days": ctx["light_days"],
        "unwell_events": ctx["unwell_events"],
        "problems": ctx["problems"],
    })

    prompt = (
        "You are Lakshya AI Calendar Advisor for an Indian college student (IST). "
        "Review ALL problems in the student's academic, career, sleep/health, and schedule snapshot below, "
        "and suggest how to make their calendar realistically better without causing burnout.\n"
        "Use plain text only (no *, #, markdown). Be specific and cite their real numbers, subjects, sleep hours, clashes, or gaps.\n"
        "Return ONLY JSON:\n"
        '{"summary": "2-3 sentence empathetic diagnosis & strategy", '
        '"advice_items": [{"title": "short actionable calendar suggestion", "category": "academic|career|health|schedule", "severity": "high|medium|low", "reason": "1-2 sentences tying directly to their problems"}]}\n\n'
        f"Student snapshot: {json.dumps(safe_ctx)}"
    )
    raw, model = await _call_llm_rest(prompt, json_mode=True, temperature=0.25, max_output_tokens=1500)
    if not raw:
        return base
    parsed = _parse_json_loose(raw)
    if not isinstance(parsed, dict):
        return base

    summary = _clean_readable_text(str(parsed.get("summary") or "").strip()) or base["summary"]
    merged_suggestions = list(base["suggestions"])
    seen_titles = {s["title"].lower() for s in merged_suggestions}
    for idx, item in enumerate(parsed.get("advice_items") or []):
        if not isinstance(item, dict):
            continue
        title = _clean_readable_text(str(item.get("title") or "").strip())
        reason = _clean_readable_text(str(item.get("reason") or "").strip())
        if not title or not reason or title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())
        merged_suggestions.append({
            "id": f"ai_sug_{idx}",
            "title": title[:120],
            "category": item.get("category") if item.get("category") in ("academic", "career", "health", "schedule") else "schedule",
            "severity": item.get("severity") if item.get("severity") in ("high", "medium", "low") else "medium",
            "reason": reason[:320],
            "action_label": None,
            "action_type": None,
            "action_payload": {},
        })

    out = {
        "summary": summary,
        "problems": ctx["problems"],
        "suggestions": merged_suggestions[:8],
        "label": AI_LABEL,
        "ai_used": True,
        "model_used": model,
    }
    try:
        cached = db.query(AICache).filter(AICache.cache_key == cache_key).first()
        exp_at = datetime.now(timezone.utc) + timedelta(hours=2)
        if cached:
            cached.payload = out
            cached.expires_at = exp_at
        else:
            db.add(AICache(cache_key=cache_key, payload=out, expires_at=exp_at))
        db.commit()
    except Exception:
        db.rollback()
    return out
