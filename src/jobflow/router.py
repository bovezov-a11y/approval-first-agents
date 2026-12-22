"""Routing is plain code: the current status decides which agent runs next, not a model."""

from collections.abc import Callable

from .agents import cv_writer, finder, reviewer
from .approval import ApprovalError, ApprovalGate, Payload
from .llm import LLM, AgentError
from .models import Application, Job, Profile, Status
from .sender import Sender

MIN_SCORE = 60
MAX_DRAFTS = 2
ATTEMPTS = 2


def _find(app, job, profile, llm):
    app.score, reason = finder.score(llm, job, profile)
    app.move(Status.SCORED if app.score >= MIN_SCORE else Status.REJECTED, reason)


def _write(app, job, profile, llm):
    app.draft = cv_writer.write(llm, job, profile, app.feedback)
    app.drafts_written += 1
    app.move(Status.DRAFTED)


def _review(app, job, profile, llm):
    approved, app.feedback = reviewer.review(llm, job, profile, app.draft)
    if approved:
        app.move(Status.AWAITING_APPROVAL)
    elif app.drafts_written < MAX_DRAFTS:
        app.move(Status.SCORED, f"revise: {app.feedback}")
    else:
        app.move(Status.NEEDS_REVIEW, app.feedback)


ROUTES = {Status.NEW: _find, Status.SCORED: _write, Status.DRAFTED: _review}


def prepare(app: Application, job: Job, profile: Profile, llm: LLM) -> Application:
    """Run agents until a human is needed or the application is finished. Never sends."""
    while app.status in ROUTES:
        step = ROUTES[app.status]
        for attempt in range(1, ATTEMPTS + 1):
            try:
                step(app, job, profile, llm)
                break
            except AgentError as exc:
                if attempt == ATTEMPTS:
                    app.error = str(exc)
                    app.move(Status.FAILED, app.error)
    return app


def payload_for(app: Application, job: Job, profile: Profile) -> Payload:
    """The recipient comes from the job record, never from a model answer."""
    return Payload(
        recipient=job.apply_to,
        subject=f"Application: {job.title} ({profile.name})",
        body=f"{reviewer.render(app.draft)}\n\n{profile.name}",
    )


def submit(
    app: Application,
    job: Job,
    profile: Profile,
    gate: ApprovalGate,
    sender: Sender,
    ask: Callable[[str], str],
) -> Application:
    if app.status is not Status.AWAITING_APPROVAL:
        raise ValueError(f"cannot submit an application that is {app.status.value}")
    approval = gate.request(payload_for(app, job, profile), ask)
    if approval is None:
        app.move(Status.CANCELLED, "not approved")
        return app
    try:
        # Rebuilt on purpose: if anything changed since the preview, the gate refuses.
        sender.send(payload_for(app, job, profile), approval)
    except ApprovalError as exc:
        app.error = str(exc)
        app.move(Status.AWAITING_APPROVAL, app.error)
        return app
    app.move(Status.SENT)
    return app
