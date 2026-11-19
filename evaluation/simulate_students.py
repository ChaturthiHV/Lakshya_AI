"""Compares two planners on simulated students (feature 96).

    python -m evaluation.simulate_students            # from the repo root
    python -m evaluation.simulate_students --out evaluation/charts/simulation_results.csv

baseline : each day's minutes are split equally across subjects. No buffer, no exam shift, no replanning, missed work is lost.
lakshya  : mirrors the real system. Every day it replans the rest of the week with the same code as the backend
           (priority score, allocation by priority, exam shift, 15% buffer) and moves missed work into later
           buffer time (planner/backlog.py).

Both planners use the same simulated student, the same daily minutes and the same random draws for "did the
student do this block today". This simulates how the planning LOGIC behaves when students behave as assumed in
scenarios.py. It does not show that Lakshya helps real students; that needs the pilot in evaluation/pilot/.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from evaluation import metrics  # noqa: E402
from evaluation.scenarios import HORIZON_DAYS, SimStudent, day_date, load_parameters, make_students  # noqa: E402
from planner.allocation import allocate  # noqa: E402
from planner.backlog import MissedWork, redistribute  # noqa: E402
from planner.buffer import split_day  # noqa: E402
from planner.models import SlackSlot, WorkItem  # noqa: E402
from planner.priority import apply_priority  # noqa: E402
from planner.scheduler import monday_of, schedule  # noqa: E402


def _done(draw: float, p: float, day_minutes: int, capacity: int, penalty: float) -> bool:
    chance = p - (penalty if capacity and day_minutes > 0.9 * capacity else 0)
    return draw < max(0.0, chance)


def _draws(student_id: int, seed: int) -> list[float]:
    """The same draw sequence for both planners: block number k on day d uses draws[d * 20 + k]."""
    rng = random.Random(seed * 100003 + student_id)
    return [rng.random() for _ in range(HORIZON_DAYS * 20)]


def run_baseline(s: SimStudent, params: dict, draws: list[float]) -> dict:
    need = {x.subject_id: x.need_minutes for x in s.subjects}
    done = dict.fromkeys(need, 0)
    planned = completed = 0
    for d in range(HORIZON_DAYS):
        live = [x for x in s.subjects if d <= x.exam_day]
        if not live:
            continue
        share = (s.day_capacity // len(live)) // 15 * 15
        day_min = share * len(live)
        for k, x in enumerate(live):
            planned += share
            if _done(draws[d * 20 + k], s.p_complete, day_min, s.day_capacity, params["overload_penalty"]):
                completed += share
                done[x.subject_id] += share
    return metrics.student_metrics(done, need, planned, completed, params["prepared_threshold"])


def run_lakshya(s: SimStudent, params: dict, draws: list[float]) -> dict:
    need = {x.subject_id: x.need_minutes for x in s.subjects}
    exam = {x.subject_id: x.exam_day for x in s.subjects}
    done = dict.fromkeys(need, 0)
    planned = completed = 0
    carried: dict = {}  # date -> [(subject_id, minutes, carried_over)] placed by the backlog

    for d in range(HORIZON_DAYS):
        today = day_date(d)
        week_end = monday_of(today) + timedelta(days=6)
        days = [today + timedelta(days=i) for i in range((week_end - today).days + 1)]
        caps = {}
        for dd in days:
            kept = sum(m for _, m, _ in carried.get(dd, []))
            caps[dd] = max(0, s.day_capacity - kept)
        live = [x for x in s.subjects if d <= x.exam_day]
        today_tasks: list[tuple[str, int, int]] = []  # (subject, minutes, carried_over)
        if live and caps:
            items = [
                WorkItem(x.subject_id, x.subject_id, "academic", 0, subject_id=x.subject_id, subject_name=x.subject_id,
                         exam_date=day_date(x.exam_day), next_date=day_date(x.exam_day), difficulty=x.difficulty, credits=x.credits)
                for x in live
            ]
            apply_priority(items, today)
            pool = sum(split_day(m)[0] for m in caps.values())
            for k, minutes in allocate(pool, {i.item_id: i.priority + 0.05 for i in items}).items():
                next(i for i in items if i.item_id == k).minutes = minutes
            items = [i for i in items if i.minutes > 0]
            plan = schedule(items, caps, today)
            today_tasks = [(t.subject_id, t.minutes, 0) for t in plan if t.day == today and t.kind != "buffer"]
            buffers = {t.day: t.minutes for t in plan if t.kind == "buffer"}
        else:
            buffers = {}
        today_tasks += [(sid, m, c) for sid, m, c in carried.get(today, [])]
        day_min = sum(m for _, m, _ in today_tasks)

        missed: list[MissedWork] = []
        for k, (sid, m, c) in enumerate(today_tasks):
            planned += m
            if _done(draws[d * 20 + k], s.p_complete, day_min, s.day_capacity, params["overload_penalty"]):
                completed += m
                done[sid] += m
            elif d < exam[sid]:
                missed.append(MissedWork(sid, "academic", m, subject_id=sid, priority=0.5, carried_over=c))
        if missed:
            slots = [SlackSlot(dd, m) for dd, m in buffers.items() if dd > today and m > 0]
            res = redistribute(missed, slots, [])
            for p in res.placed:
                if (p.day - day_date(0)).days <= exam[p.subject_id]:
                    carried.setdefault(p.day, []).append((p.subject_id, p.minutes, p.carried_over))
    return metrics.student_metrics(done, need, planned, completed, params["prepared_threshold"])


def run(params: dict | None = None) -> list[dict]:
    params = params or load_parameters()
    rows = []
    for s in make_students(params):
        draws = _draws(s.student_id, int(params["seed"]))
        rows.append({"student_id": s.student_id, "planner": "baseline", **run_baseline(s, params, draws)})
        rows.append({"student_id": s.student_id, "planner": "lakshya", **run_lakshya(s, params, draws)})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "charts" / "simulation_results.csv"))
    args = ap.parse_args()
    params = load_parameters()
    rows = run(params)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{int(params['n_students'])} simulated students, seed {int(params['seed'])}")
    print(metrics.summary_table(rows))
    for m in metrics.METRICS[1:]:
        diffs = metrics.paired_differences(rows, m)
        wins = sum(1 for x in diffs if x > 0)
        losses = sum(1 for x in diffs if x < 0)
        print(f"{m}: lakshya better for {wins}, worse for {losses}, equal for {len(diffs) - wins - losses} students")
    print(f"Per-student rows: {args.out}")
    print("Reminder: this is a simulation under assumed student behaviour, not a result about real students.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
