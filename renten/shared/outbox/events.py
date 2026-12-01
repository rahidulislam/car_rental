"""Declaring versioned domain events.

Each event is a frozen dataclass with ``event_id`` (the idempotency key
subscribers dedupe on) and ``occurred_at``. A name and version together are a
public contract: adding an optional field keeps the version; removing,
renaming or changing a field's meaning needs a new version.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

REQUIRED_FIELDS = frozenset({"event_id", "occurred_at"})
_NAME = re.compile(r"^[a-z][a-z_]*(\.[a-z][a-z_]*)+$")


@dataclass(frozen=True, slots=True)
class EventType:
    name: str
    version: int


_type_by_class: dict[type[Any], EventType] = {}
_class_by_type: dict[EventType, type[Any]] = {}


def event[C: type[Any]](name: str, version: int) -> Callable[[C], C]:
    """Register a frozen dataclass as event ``name`` at ``version``."""
    if not _NAME.match(name):
        raise ValueError(f"event name {name!r} must be dotted lowercase")
    if version < 1:
        raise ValueError("event version starts at 1")
    key = EventType(name, version)

    def register(cls: C) -> C:
        params = getattr(cls, "__dataclass_params__", None)
        if params is None or not params.frozen:
            raise TypeError(f"{cls.__name__} must be a frozen dataclass")
        missing = REQUIRED_FIELDS - {f.name for f in dataclasses.fields(cls)}
        if missing:
            raise TypeError(f"{cls.__name__} lacks {sorted(missing)}")
        if _class_by_type.get(key, cls) is not cls:
            raise ValueError(f"{name} v{version} is already registered")
        _type_by_class[cls] = key
        _class_by_type[key] = cls
        return cls

    return register


def event_type_of(instance: object) -> EventType:
    try:
        return _type_by_class[type(instance)]
    except KeyError:
        raise LookupError(
            f"{type(instance).__name__} is not a registered event"
        ) from None
