"""Transactional outbox (ADR-006).

Services call ``publish(event)`` inside the transaction that changes state;
the relay later hands each event to its subscribers. Nothing external runs
inside the business transaction.

Public API: ``events.event`` (declare an event), ``handlers.subscribe``
(react to one), ``services.publish`` and ``services.relay_pending``.
"""
