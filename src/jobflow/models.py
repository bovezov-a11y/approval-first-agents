from dataclasses import dataclass, field
from enum import Enum


class Status(Enum):
    NEW = "new"
    SCORED = "scored"
    REJECTED = "rejected"
    DRAFTED = "drafted"
    NEEDS_REVIEW = "needs_review"
    AWAITING_APPROVAL = "awaiting_approval"
    CANCELLED = "cancelled"
    SENT = "sent"
    FAILED = "failed"


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    company: str
    apply_to: str
    description: str


@dataclass(frozen=True)
class Profile:
    name: str
    facts: dict[str, str]


@dataclass(frozen=True)
class Bullet:
    text: str
    fact_ids: tuple[str, ...]


@dataclass(frozen=True)
class Draft:
    headline: str
    bullets: tuple[Bullet, ...]
    cover_note: str


@dataclass
class Application:
    job_id: str
    status: Status = Status.NEW
    score: int | None = None
    draft: Draft | None = None
    feedback: str = ""
    drafts_written: int = 0
    error: str = ""
    history: list[str] = field(default_factory=list)

    def move(self, status: Status, note: str = "") -> None:
        self.status = status
        note = "".join(c for c in note if c.isprintable())  # notes come from models
        self.history.append(f"{status.value}: {note}" if note else status.value)
