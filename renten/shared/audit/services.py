from collections.abc import Mapping
from typing import Any

from renten.shared.actors import ActorRef
from renten.shared.audit.models import AuditLog
from renten.shared.clock import Clock


def record_audit(
    *,
    actor: ActorRef,
    action: str,
    target_type: str,
    target_id: str,
    clock: Clock,
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
) -> AuditLog:
    """Append one audit entry. Call it in the same transaction as the change,
    so the entry and the change commit together."""
    return AuditLog.objects.create(
        occurred_at=clock.now(),
        actor_kind=actor.kind,
        actor_id=actor.id,
        actor_label=actor.label,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=dict(before) if before is not None else None,
        after=dict(after) if after is not None else None,
    )
