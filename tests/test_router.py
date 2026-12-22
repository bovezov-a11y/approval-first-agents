from dataclasses import replace

import pytest
from conftest import ScriptedLLM

from jobflow.approval import ApprovalGate
from jobflow.models import Application, Status
from jobflow.router import prepare, submit
from jobflow.sender import Outbox, Sender


def run(llm, job, profile):
    return prepare(Application(job.id), job, profile, llm)


def test_a_good_match_goes_finder_writer_reviewer_then_waits(job, profile, good):
    llm = ScriptedLLM(finder=[good["score"]], cv_writer=[good["draft"]], reviewer=[good["approve"]])
    app = run(llm, job, profile)
    assert app.status is Status.AWAITING_APPROVAL
    assert llm.calls == ["finder", "cv_writer", "reviewer"]


def test_a_weak_match_stops_after_the_finder(job, profile):
    llm = ScriptedLLM(finder=[{"score": 20, "reason": "Needs 8 years."}])
    app = run(llm, job, profile)
    assert app.status is Status.REJECTED
    assert llm.calls == ["finder"]


def test_a_revision_goes_back_to_the_writer(job, profile, good):
    llm = ScriptedLLM(
        finder=[good["score"]],
        cv_writer=[good["draft"], good["draft"]],
        reviewer=[good["revise"], good["approve"]],
    )
    assert run(llm, job, profile).status is Status.AWAITING_APPROVAL
    assert llm.calls == ["finder", "cv_writer", "reviewer", "cv_writer", "reviewer"]


def test_two_rejected_drafts_are_never_offered_for_sending(job, profile, good):
    llm = ScriptedLLM(
        finder=[good["score"]],
        cv_writer=[good["draft"], good["draft"]],
        reviewer=[good["revise"], good["revise"]],
    )
    assert run(llm, job, profile).status is Status.NEEDS_REVIEW


def test_one_failure_is_retried(job, profile, good):
    from jobflow.llm import AgentError

    llm = ScriptedLLM(
        finder=[AgentError("timeout"), good["score"]],
        cv_writer=[good["draft"]],
        reviewer=[good["approve"]],
    )
    assert run(llm, job, profile).status is Status.AWAITING_APPROVAL


@pytest.mark.parametrize(
    "bad",
    [
        {
            "headline": "x",
            "bullets": [{"text": "Led a team.", "fact_ids": ["f9"]}],
            "cover_note": "",
        },
        {
            "headline": "x",
            "bullets": [{"text": "Built 40 tools.", "fact_ids": ["f1"]}],
            "cover_note": "",
        },
        {"headline": "x", "bullets": [], "cover_note": ""},
        {"headline": "x"},
    ],
    ids=["unknown-fact", "invented-number", "empty", "malformed"],
)
def test_a_draft_that_is_not_backed_by_facts_fails_closed(job, profile, good, bad):
    llm = ScriptedLLM(finder=[good["score"]], cv_writer=[bad, bad])
    app = run(llm, job, profile)
    assert app.status is Status.FAILED
    assert app.error


def waiting_app(job, profile, good):
    llm = ScriptedLLM(finder=[good["score"]], cv_writer=[good["draft"]], reviewer=[good["approve"]])
    return run(llm, job, profile)


def test_yes_sends_to_the_address_from_the_job_not_from_the_model(tmp_path, job, profile, good):
    app, gate, outbox = waiting_app(job, profile, good), ApprovalGate(), Outbox(tmp_path)
    submit(app, job, profile, gate, Sender(gate, outbox), lambda _: "yes")
    assert app.status is Status.SENT
    assert [m.recipient for m in outbox.messages()] == ["jobs@example.com"]


def test_no_cancels(tmp_path, job, profile, good):
    app, gate, outbox = waiting_app(job, profile, good), ApprovalGate(), Outbox(tmp_path)
    submit(app, job, profile, gate, Sender(gate, outbox), lambda _: "no")
    assert app.status is Status.CANCELLED
    assert outbox.messages() == []


def test_a_draft_edited_after_the_preview_needs_a_new_yes(tmp_path, job, profile, good):
    app, gate, outbox = waiting_app(job, profile, good), ApprovalGate(), Outbox(tmp_path)

    def approve_then_change(_preview):
        app.draft = replace(app.draft, cover_note="Something you never saw.")
        return "yes"

    submit(app, job, profile, gate, Sender(gate, outbox), approve_then_change)
    assert app.status is Status.AWAITING_APPROVAL
    assert outbox.messages() == []


@pytest.mark.parametrize("status", [s for s in Status if s is not Status.AWAITING_APPROVAL])
def test_only_a_waiting_application_can_be_submitted(tmp_path, job, profile, good, status):
    app, gate, outbox = waiting_app(job, profile, good), ApprovalGate(), Outbox(tmp_path)
    app.status = status
    with pytest.raises(ValueError):
        submit(app, job, profile, gate, Sender(gate, outbox), lambda _: "yes")
    assert outbox.messages() == []


def test_model_text_in_the_history_cannot_control_the_terminal(job, profile):
    llm = ScriptedLLM(finder=[{"score": 10, "reason": "no\x1b[8m fit\r"}])
    assert run(llm, job, profile).history == ["rejected: no[8m fit"]
