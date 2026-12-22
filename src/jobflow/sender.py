"""The only way out. This repository ships one destination: a local demo outbox."""

import json
from dataclasses import asdict
from pathlib import Path

from .approval import Approval, ApprovalGate, Payload


class Outbox:
    """A folder of JSON files that stands in for email. Nothing touches the network."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def deliver(self, payload: Payload) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{len(self.messages()) + 1:04d}.json"
        path.write_text(json.dumps(asdict(payload), indent=2, ensure_ascii=False))
        return path

    def messages(self) -> list[Payload]:
        return [Payload(**json.loads(p.read_text())) for p in sorted(self.folder.glob("*.json"))]


class Sender:
    def __init__(self, gate: ApprovalGate, outbox: Outbox):
        self._gate = gate
        self._outbox = outbox

    def send(self, payload: Payload, approval: Approval | None) -> Path:
        self._gate.consume(approval, payload)
        return self._outbox.deliver(payload)
