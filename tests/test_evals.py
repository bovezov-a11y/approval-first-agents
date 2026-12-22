import importlib.util
import json
from pathlib import Path

from conftest import ScriptedLLM

EVALS = Path(__file__).parent.parent / "evals"
spec = importlib.util.spec_from_file_location("run_evals", EVALS / "run_evals.py")
run_evals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_evals)


def test_the_runner_counts_passes_and_errors():
    """Checks the harness itself with scripted answers; this is not a model result."""
    cases = json.loads((EVALS / "cases.json").read_text())
    llm = ScriptedLLM(
        finder=[{"score": 90, "reason": ""}] * len(cases["finder"]),
        reviewer=[{"verdict": "approve", "feedback": ""}],
    )
    rows = run_evals.evaluate(llm, cases)
    assert len(rows) == len(cases["finder"]) + len(cases["reviewer"])
    assert [got for name, _, got in rows if name.startswith("reviewer")] == [
        "approve",
        "error",
        "error",
        "error",
    ]
