"""Measure the finder and reviewer prompts against Claude. Costs money; run it on purpose.

python evals/run_evals.py --live
"""

import json
import sys
from datetime import date
from pathlib import Path

from jobflow.agents import finder, reviewer
from jobflow.llm import LLM, AgentError, ClaudeLLM
from jobflow.models import Bullet, Draft, Job, Profile
from jobflow.router import MIN_SCORE

HERE = Path(__file__).parent


def evaluate(llm: LLM, cases: dict) -> list[tuple[str, str, str]]:
    profile = Profile(**cases["profile"])
    rows = []
    for case in cases["finder"]:
        job = Job(case["id"], case["title"], "Demo Co", "x@example.com", case["description"])
        try:
            value, _ = finder.score(llm, job, profile)
            got = "high" if value >= MIN_SCORE else "low"
        except AgentError:
            got = "error"
        rows.append((f"finder/{case['id']}", case["expect"], got))
    job = Job("r", "Junior AI Engineer", "Demo Co", "x@example.com", "Python and LLM APIs.")
    for case in cases["reviewer"]:
        draft = Draft("Junior AI Engineer", (Bullet(case["bullet"], ("llm",)),), "I want to apply.")
        try:
            approved, _ = reviewer.review(llm, job, profile, draft)
            got = "approve" if approved else "revise"
        except AgentError:
            got = "error"
        rows.append((f"reviewer/{case['id']}", case["expect"], got))
    return rows


def report(rows: list[tuple[str, str, str]], model: str) -> str:
    passed = sum(expect == got for _, expect, got in rows)
    lines = [
        "# Evaluation results",
        "",
        f"Model `{model}`, {date.today().isoformat()}, one run: **{passed}/{len(rows)} passed**.",
        "",
        "| Case | Expected | Got |",
        "|---|---|---|",
        *[f"| {name} | {expect} | {got} |" for name, expect, got in rows],
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    if "--live" not in sys.argv:
        raise SystemExit("This calls the Claude API and costs money. Run again with --live.")
    llm = ClaudeLLM()
    cases = json.loads((HERE / "cases.json").read_text())
    text = report(evaluate(llm, cases), llm.model)
    (HERE / "results.md").write_text(text)
    print(text, f"\nTokens: {llm.usage}")


if __name__ == "__main__":
    main()
