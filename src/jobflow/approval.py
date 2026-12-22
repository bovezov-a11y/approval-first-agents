"""The approval gate: an approval is a signed, single-use, expiring permission for one exact payload.

The signing key is random and lives only in this process. Agents never receive the gate.
This protects against bugs and model output, not against someone who can edit this code.
"""

import hashlib
import hmac
import json
import secrets
import time
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass


def _clean(text: str, keep: str = "") -> str:
    """Drop control and format characters, which could hide text in the terminal preview."""
    return "".join(c for c in text if c in keep or not unicodedata.category(c).startswith("C"))


@dataclass(frozen=True)
class Payload:
    """Everything that leaves the program. What you see in the preview is this object."""

    recipient: str
    subject: str
    body: str

    def __post_init__(self):
        object.__setattr__(self, "recipient", _clean(self.recipient))
        object.__setattr__(self, "subject", _clean(self.subject))
        object.__setattr__(self, "body", _clean(self.body, keep="\n\t"))

    def fingerprint(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def preview(self) -> str:
        return f"To: {self.recipient}\nSubject: {self.subject}\n\n{self.body}"


@dataclass(frozen=True)
class Approval:
    fingerprint: str
    nonce: str
    expires_at: float
    signature: str


class ApprovalError(Exception):
    """Raised when a send is attempted without a valid approval."""


class ApprovalGate:
    def __init__(self, ttl_seconds: float = 600, clock: Callable[[], float] = time.time):
        self._key = secrets.token_bytes(32)
        self._ttl = ttl_seconds
        self._clock = clock
        self._used: set[str] = set()

    def request(self, payload: Payload, ask: Callable[[str], str]) -> Approval | None:
        """Show the payload to a human. Only the single word "yes" approves."""
        if ask(payload.preview()).strip().lower() != "yes":
            return None
        fingerprint = payload.fingerprint()
        nonce = secrets.token_hex(16)
        expires_at = self._clock() + self._ttl
        return Approval(fingerprint, nonce, expires_at, self._sign(fingerprint, nonce, expires_at))

    def consume(self, approval: Approval | None, payload: Payload) -> None:
        """Check an approval against the payload about to be sent, and use it up."""
        if not isinstance(approval, Approval):
            raise ApprovalError("no approval")
        expected = self._sign(approval.fingerprint, approval.nonce, approval.expires_at)
        if not hmac.compare_digest(expected, approval.signature):
            raise ApprovalError("approval was not issued by this gate")
        if approval.fingerprint != payload.fingerprint():
            raise ApprovalError("content changed after approval; ask again")
        if self._clock() > approval.expires_at:
            raise ApprovalError("approval expired; ask again")
        if approval.nonce in self._used:
            raise ApprovalError("approval already used")
        self._used.add(approval.nonce)

    def _sign(self, fingerprint: str, nonce: str, expires_at: float) -> str:
        message = f"{fingerprint}|{nonce}|{expires_at}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()
