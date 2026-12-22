import argparse
import json
import sys
from pathlib import Path

from .approval import ApprovalGate
from .llm import LLM, ClaudeLLM, DemoLLM
from .models import Application, Job, Profile, Status
from .router import payload_for, prepare, submit
from .sender import Outbox, Sender

DEMO = Path(__file__).resolve().parents[2] / "demo"


def ask_in_terminal(preview: str) -> str:
    """Approval needs a person at a terminal. Piped or scheduled input counts as no."""
    print(f"\n----- will be sent -----\n{preview}\n------------------------")
    if not sys.stdin.isatty():
        print("No interactive terminal: treating this as no.")
        return ""
    try:
        return input('Type "yes" to send, anything else to cancel: ')
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def run(jobs: list[Job], profile: Profile, llm: LLM, out: Path, ask=ask_in_terminal) -> list:
    gate = ApprovalGate()
    sender = Sender(gate, Outbox(out / "outbox"))
    applications = []
    for job in jobs:
        app = prepare(Application(job.id), job, profile, llm)
        print(f"\n== {job.title} at {job.company} (score {app.score})")
        for line in app.history:
            print(f"   {line}")
        if app.status is Status.AWAITING_APPROVAL:
            submit(app, job, profile, gate, sender, ask)
            print(f"-> {app.status.value}")
        applications.append(app)
    out.mkdir(parents=True, exist_ok=True)
    state = [
        {
            "job": job.id,
            "status": app.status.value,
            "score": app.score,
            "history": app.history,
            "content": payload_for(app, job, profile).body if app.draft else None,
        }
        for job, app in zip(jobs, applications, strict=True)
    ]
    (out / "applications.json").write_text(json.dumps(state, indent=2, ensure_ascii=False))
    return applications


def _load(jobs: Path, profile: Path) -> tuple[list[Job], Profile]:
    return (
        [Job(**item) for item in json.loads(jobs.read_text())],
        Profile(**json.loads(profile.read_text())),
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="jobflow", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="fictional data, recorded answers, no API key")
    live = commands.add_parser("run", help="your data, answered by Claude (costs money)")
    live.add_argument("--jobs", type=Path, required=True)
    live.add_argument("--profile", type=Path, required=True)
    for command in commands.choices.values():
        command.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)

    if args.command == "demo":
        print("DEMO MODE: fictional data and recorded answers. Nothing leaves this computer.")
        jobs, profile = _load(DEMO / "jobs.json", DEMO / "profile.json")
        llm = DemoLLM(json.loads((DEMO / "responses.json").read_text()))
    else:
        jobs, profile = _load(args.jobs, args.profile)
        llm = ClaudeLLM()
    run(jobs, profile, llm, args.out)
    print(f"\nState and demo outbox are in {args.out}/")
