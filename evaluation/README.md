# Evaluation (feature 96, owner: Drishti)

Two parts. Report them separately and say which is which.

1. **Simulation** (`simulate_students.py`, `scenarios.py`, `metrics.py`, `notebooks/lakshya_simulation.ipynb`).
   200 simulated students, a fixed seed, two planners, the same random draws for both. It runs the real planner code from `backend/planner`.
   Student behaviour is an assumption (see `scenarios.py`; override in `data/simulation/parameters.csv`).
   Run: `python -m evaluation.simulate_students` from the repo root. No database, no network.
2. **Pilot** (`pilot/`): a small usability pilot with real students. Report it as a pilot (n = how many), not as proof of effect.
   Collect consent first, store answers without names or USNs.

## What the simulation shows today (seed 2026, default assumptions)

Run it yourself before quoting any number. At the time of writing:

- the share of exams reaching 70% of the needed study time was higher with Lakshya than with the equal-split baseline;
- the average preparation across subjects was about the same;
- the **least-prepared subject was clearly worse** with Lakshya: priority weighting gives low-priority subjects very little time;
- Lakshya keeps 15% of each day as buffer; when nothing is missed that time is unused, which costs it some completion.

These are findings about the planner design under assumed behaviour. The weak spot (starved low-priority subjects) is worth a design note in the report
and a possible floor on each subject's weekly minutes. Do not tune parameters until the result looks good; report the sensitivity instead.

## Limits to state in the report

- The completion model, need-per-credit and exam dates are assumptions.
- The baseline is a simple equal-split planner, not a published method.
- Simulation says nothing about motivation, trust in the app or usability. Only the pilot can.
