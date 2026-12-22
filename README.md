# approval-first-agents

A small multi-agent job application pipeline in Python where **nothing is sent until a human says
yes to that exact text**.

It is a rewrite, for publishing, of one workflow from my private personal agent system.

<!-- Demo video goes here. When it is added, keep this note next to it:
"The voice assistant shown is a private component and is not included in this repository." -->

## The problem

An agent that writes and sends on its own can invent experience, pick up instructions hidden in a
job ad, or send something you never read. A prompt that says "ask first" does not prevent any of
that. Here the rule lives in code.

## How it works

```mermaid
flowchart TD
    J[Job ad] --> F[Finder scores it]
    F -->|below 60| X[rejected]
    F --> W[CV writer tailors]
    W --> R[Reviewer checks]
    R -->|revise, once| W
    R -->|still not good| N[needs_review: never sent]
    R -->|approve| H{You read it and type yes}
    H -->|anything else| C[cancelled]
    H -->|yes| G[Gate checks the fingerprint]
    G -->|content changed| H
    G --> S[Demo outbox]
```

Routing is plain code: the status of an application decides which agent runs next. An agent that
fails is retried once, then the application is `failed` and nothing is offered for sending.

| Agent | Input | Output | Tools | Check in code |
|---|---|---|---|---|
| Finder | job ad, facts | score 0-100 and reason | none | score is an integer in range |
| CV writer | job ad, facts | bullets citing fact ids, cover note | none | ids exist, numbers come from the facts |
| Reviewer | job ad, facts, draft | approve or revise | none | verdict is one of the two |

## The approval step

- The preview you see **is** the object that gets sent: recipient, subject and body. The recipient
  comes from the job record, never from a model answer.
- Typing `yes` issues an approval signed with a random key that exists only in that process. It is
  bound to a SHA-256 fingerprint of the content, works once and expires after 10 minutes.
- If the content changes after the preview, the send is refused and needs a new approval.
- Without an interactive terminal (a pipe, cron, CI) the answer is always no.
- Control and invisible characters are stripped, so text cannot be hidden in the preview or
  in the printed history.
- Only `sender.py` calls the outbox. A test fails if another module does.

Each of these has a test in [`tests/test_approval.py`](tests/test_approval.py),
[`tests/test_router.py`](tests/test_router.py) or [`tests/test_demo.py`](tests/test_demo.py).

**What this does not protect against:** someone who can edit the code or run Python on your
machine. It guards against bugs and model output, not against a hostile user of the computer.

## Quick start (demo mode)

Needs Python 3.11 or newer. No API key, no network calls while it runs.

```bash
git clone https://github.com/bovezov-a11y/approval-first-agents.git
cd approval-first-agents
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
jobflow demo
```

You get three fictional jobs: one is revised once by the reviewer, one passes directly and one is
rejected. Type `yes` to "send": the message is written to `out/outbox/`. **Nothing is emailed; this
repository has no real sending code.**

Demo mode replays recorded answers from `demo/responses.json`. It shows the pipeline and the gate,
not the quality of a model.

## Live mode

Claude answers instead of the recordings. This costs money. Sending still goes to the local outbox.

```bash
pip install -e ".[live]"
export ANTHROPIC_API_KEY=...
jobflow run --jobs demo/jobs.json --profile demo/profile.json
```

`JOBFLOW_MODEL` overrides the default model (`claude-opus-5-6`).

## Tests and evaluation

```bash
pip install -e ".[dev]"
ruff check . && pytest
```

The tests use scripted answers and cover routing, retries, fail-closed drafts and the gate.

`python evals/run_evals.py --live` runs 10 cases against the real model: can the finder reject a
poor match and ignore an instruction planted in a job ad, and does the reviewer catch invented
experience. **No results are published yet**; the runner writes `evals/results.md`.

## Design decisions

- **A code router, not an LLM supervisor.** The order of steps is fixed, so a model choosing it
  would add cost and a way to skip the reviewer.
- **Agents have no tools.** Text from a job ad can influence a score or a draft, but no agent can
  send or read anything.
- **A second model call checks the first**, and a few deterministic checks back it up, because the
  reviewer can be wrong too.
- **Fail closed.** A malformed answer, a refusal or an expired approval ends in "not sent".
- **No framework.** The routing is one short file; a framework would hide what I want to show.

## Limitations

- No real email or job board integration, on purpose.
- State is written at the end of a run; an interrupted run cannot be resumed.
- The code checks cited ids and numbers, not meaning. Catching a false claim without a number
  relies on the reviewer and on you reading the preview.
- Used approvals are remembered in memory, which is enough because the signing key dies with the
  process.
- The job ad is wrapped in tags to mark it as data. That is a hint to the model, not a defence.

## Stack

Python 3.11+, standard library only in demo mode, Anthropic SDK for live mode, pytest, Ruff,
GitHub Actions, gitleaks.

## License

[MIT](LICENSE)
