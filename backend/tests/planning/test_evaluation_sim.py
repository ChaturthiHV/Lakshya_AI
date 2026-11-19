"""The simulation must be deterministic and runnable without the backend database."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from evaluation import metrics, simulate_students  # noqa: E402
from evaluation.scenarios import load_parameters  # noqa: E402


def test_small_run_is_deterministic_and_complete():
    params = {**load_parameters(), "n_students": 12}
    a, b = simulate_students.run(params), simulate_students.run(params)
    assert a == b and len(a) == 24
    assert {r["planner"] for r in a} == {"baseline", "lakshya"}
    for r in a:
        for m in metrics.METRICS:
            assert 0 <= r[m] <= 1
    assert len(metrics.paired_differences(a, "mean_exam_prep")) == 12
