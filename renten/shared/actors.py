"""Who performed an action, as recorded in audit entries.

A reference, not a foreign key: actors live in different places (tenant
users, platform support staff in the public schema, background jobs), and
the audit trail must outlive a deleted account.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ActorKind(StrEnum):
    USER = "user"
    PLATFORM_USER = "platform_user"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class ActorRef:
    kind: ActorKind
    id: str
    label: str

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("ActorRef.id must not be empty")

    @classmethod
    def system(cls, job: str) -> ActorRef:
        """A background job or relay, named by what it is (``"expire_hold"``)."""
        return cls(ActorKind.SYSTEM, job, job)
