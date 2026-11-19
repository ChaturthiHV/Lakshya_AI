"""Metrics for the simulation. Plain Python so the Colab notebook needs no extra packages."""
from __future__ import annotations

from statistics import mean, pstdev


def student_metrics(done: dict[str, int], need: dict[str, int], planned: int, completed: int, threshold: float) -> dict:
    prep = {k: min(1.0, done[k] / need[k]) if need[k] else 1.0 for k in need}
    return {
        "completion_rate": round(completed / planned, 4) if planned else 0.0,
        "mean_exam_prep": round(mean(prep.values()), 4),
        "min_exam_prep": round(min(prep.values()), 4),
        "exams_prepared_share": round(sum(1 for v in prep.values() if v >= threshold) / len(prep), 4),
    }


METRICS = ("completion_rate", "mean_exam_prep", "min_exam_prep", "exams_prepared_share")


def summary(rows: list[dict]) -> dict[str, dict[str, tuple[float, float]]]:
    """planner -> metric -> (mean, standard deviation across students)."""
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for planner in sorted({r["planner"] for r in rows}):
        mine = [r for r in rows if r["planner"] == planner]
        out[planner] = {m: (mean(r[m] for r in mine), pstdev(r[m] for r in mine)) for m in METRICS}
    return out


def summary_table(rows: list[dict]) -> str:
    s = summary(rows)
    head = f"{'metric':<24}" + "".join(f"{p:>22}" for p in s)
    lines = [head]
    for m in METRICS:
        lines.append(f"{m:<24}" + "".join(f"{s[p][m][0]:>14.3f} (sd {s[p][m][1]:.2f})" for p in s))
    return "\n".join(lines)


def paired_differences(rows: list[dict], metric: str, a: str = "lakshya", b: str = "baseline") -> list[float]:
    by = {(r["student_id"], r["planner"]): r[metric] for r in rows}
    ids = sorted({r["student_id"] for r in rows})
    return [by[(i, a)] - by[(i, b)] for i in ids if (i, a) in by and (i, b) in by]
