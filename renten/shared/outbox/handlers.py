"""Subscribers to outbox events.

A context registers its handlers itself (for example in ``AppConfig.ready``)
because the shared kernel never imports a context. Delivery is
at-least-once: a handler may see the same ``event_id`` again after a retry
and must ignore repeats.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from renten.shared.outbox.events import EventType


@dataclass(frozen=True, slots=True)
class Envelope:
    """What a handler receives: the event's JSON payload plus its identity."""

    event_id: UUID
    name: str
    version: int
    occurred_at: datetime
    payload: dict[str, Any]


Handler = Callable[[Envelope], None]


class HandlerRegistry:
    def __init__(self) -> None:
        self._handlers: defaultdict[EventType, list[Handler]] = defaultdict(list)

    def subscribe(self, name: str, version: int) -> Callable[[Handler], Handler]:
        def register(handler: Handler) -> Handler:
            self._handlers[EventType(name, version)].append(handler)
            return handler

        return register

    def handlers_for(self, event_type: EventType) -> tuple[Handler, ...]:
        return tuple(self._handlers.get(event_type, ()))


handlers = HandlerRegistry()
subscribe = handlers.subscribe
