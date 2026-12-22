import json

from jobflow.cli import DEMO, _load, run
from jobflow.llm import DemoLLM
from jobflow.models import Status
from jobflow.sender import Outbox


def demo_run(tmp_path, answer):
    jobs, profile = _load(DEMO / "jobs.json", DEMO / "profile.json")
    llm = DemoLLM(json.loads((DEMO / "responses.json").read_text()))
    return run(jobs, profile, llm, tmp_path, ask=lambda _: answer)


def test_demo_sends_only_what_was_approved(tmp_path):
    apps = demo_run(tmp_path, "yes")
    assert [a.status for a in apps] == [Status.SENT, Status.SENT, Status.REJECTED]
    assert len(Outbox(tmp_path / "outbox").messages()) == 2


def test_demo_without_a_yes_sends_nothing(tmp_path):
    apps = demo_run(tmp_path, "")
    assert Status.SENT not in [a.status for a in apps]
    assert Outbox(tmp_path / "outbox").messages() == []


def test_piped_input_cannot_approve(monkeypatch, tmp_path):
    import io

    from jobflow.cli import main

    monkeypatch.setattr("sys.stdin", io.StringIO("yes\nyes\n"))
    main(["demo", "--out", str(tmp_path)])
    assert Outbox(tmp_path / "outbox").messages() == []
