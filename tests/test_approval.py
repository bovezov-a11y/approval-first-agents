import ast
from dataclasses import replace
from pathlib import Path

import pytest

from jobflow.approval import ApprovalError, ApprovalGate, Payload
from jobflow.sender import Outbox, Sender

PAYLOAD = Payload("jobs@example.com", "Application: Junior AI Engineer", "Hello, here is my CV.")


@pytest.fixture
def setup(tmp_path):
    gate = ApprovalGate()
    outbox = Outbox(tmp_path)
    return gate, Sender(gate, outbox), outbox


def test_sends_exactly_what_was_approved(setup):
    gate, sender, outbox = setup
    sender.send(PAYLOAD, gate.request(PAYLOAD, lambda _: "yes"))
    assert outbox.messages() == [PAYLOAD]


@pytest.mark.parametrize(
    "answer", ["", "no", "y", "ok", "yes but not now", "yes, don't send", "YESS"]
)
def test_anything_but_a_plain_yes_is_a_no(setup, answer):
    gate, _, _ = setup
    assert gate.request(PAYLOAD, lambda _: answer) is None


def test_nothing_is_sent_without_an_approval(setup):
    _, sender, outbox = setup
    with pytest.raises(ApprovalError):
        sender.send(PAYLOAD, None)
    assert outbox.messages() == []


@pytest.mark.parametrize(
    "field,value",
    [("recipient", "other@example.com"), ("subject", "Changed"), ("body", "Hello, here is my CV!")],
)
def test_changed_content_needs_a_new_approval(setup, field, value):
    gate, sender, outbox = setup
    approval = gate.request(PAYLOAD, lambda _: "yes")
    with pytest.raises(ApprovalError, match="changed"):
        sender.send(replace(PAYLOAD, **{field: value}), approval)
    assert outbox.messages() == []


def test_an_approval_works_only_once(setup):
    gate, sender, outbox = setup
    approval = gate.request(PAYLOAD, lambda _: "yes")
    sender.send(PAYLOAD, approval)
    with pytest.raises(ApprovalError, match="used"):
        sender.send(PAYLOAD, approval)
    assert len(outbox.messages()) == 1


def test_an_approval_expires(tmp_path):
    now = [1000.0]
    gate = ApprovalGate(ttl_seconds=60, clock=lambda: now[0])
    approval = gate.request(PAYLOAD, lambda _: "yes")
    now[0] += 61
    with pytest.raises(ApprovalError, match="expired"):
        Sender(gate, Outbox(tmp_path)).send(PAYLOAD, approval)


def test_a_forged_approval_is_rejected(setup):
    gate, sender, outbox = setup
    other = ApprovalGate().request(PAYLOAD, lambda _: "yes")
    with pytest.raises(ApprovalError, match="not issued"):
        sender.send(PAYLOAD, other)
    real = gate.request(PAYLOAD, lambda _: "yes")
    with pytest.raises(ApprovalError):
        sender.send(PAYLOAD, replace(real, expires_at=real.expires_at + 999))
    assert outbox.messages() == []


def test_terminal_control_characters_cannot_hide_text_from_the_reviewer():
    payload = Payload("a@example.com", "s\r\nx", "visible\x1b[2Khidden\u202e")
    assert "\x1b" not in payload.body and "\u202e" not in payload.body
    assert "\n" not in payload.subject and "\r" not in payload.subject


def test_only_the_sender_delivers():
    """No other module may call the outbox: the gate cannot be walked around by accident."""
    src = Path(__file__).parent.parent / "src" / "jobflow"
    callers = {
        path.name
        for path in src.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "deliver"
    }
    assert callers == {"sender.py"}
