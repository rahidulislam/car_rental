"""Test helpers shared by every context's tests."""

from __future__ import annotations

from dataclasses import dataclass, field

from renten.shared.actors import ActorKind, ActorRef


@dataclass(frozen=True)
class StaticActor:
    """An ``Actor`` with a fixed permission set."""

    permissions: frozenset[str]
    ref: ActorRef = field(default=ActorRef(ActorKind.USER, "1", "Test user"))


def actor_with(*permissions: str) -> StaticActor:
    return StaticActor(frozenset(permissions))
