# ADR-012: How contexts are wired, how upstream asks downstream, and hold expiry in Phase 1

- **Status:** Accepted for Phase 1 (2026-12-01); revisit with django-tenants
  (Phase 2)
- **Relates to:** ADR-005 (exclusion constraint), ADR-006 (outbox), ADR-009
  (`ScheduledJob`), ADR-011 (layout)

## Context

The design wires real implementations into services in
`renten/shared/container.py`. But the import contract says the shared kernel
depends on no context, so a container there would break it.

The booking PR also needed two things the design leaves open:
- **Fleet needs to know about bookings.** It must refuse a block over a
  booking, and refuse to retire a vehicle with upcoming bookings. Fleet is
  upstream and may not import bookings.
- **Unpaid holds need to expire.** ADR-009 puts time-based work in a
  `ScheduledJob` table in the platform's `public` schema. Rental may not
  import the platform, and Phase 1 has a single schema.

## Decision

1. **No `shared/container.py`.** Services take their collaborators as
   optional constructor arguments with the real implementation as the default,
   e.g. `BookingService(clock, pricing=None, fleet=None)`. Tests pass fakes. If
   a composition root is needed later (API views, Celery), it lives in
   `renten/config`, which may import every context.
2. **Upstream asks downstream through a registered interface.** The upstream
   context defines a `Protocol` and a `register_…()` function. The downstream
   context registers its implementation in `AppConfig.ready()`. Example:
   `fleet.services.BookingCheck`, registered by `BookingsConfig`. Two rules
   apply:
   - **Fail closed:** with nothing registered, the upstream refuses the action
     (`ImproperlyConfigured`) instead of skipping the check.
   - **Contracts still apply:** import-linter still forbids upstream →
     downstream imports.
3. **Hold expiry in Phase 1 is a sweep, not `ScheduledJob`.**
   - `BookingService.expire_due_holds()` selects held bookings whose
     `hold_expires_at` has passed. It uses a partial index and
     `FOR UPDATE SKIP LOCKED`, and expires one booking per transaction.
   - `manage.py expire_holds` runs it from cron every minute until Celery
     exists.
   - Until the sweep runs, availability and new holds treat a lapsed hold as
     free.

## Consequences

- **Registry order matters:** fleet only works once bookings has loaded. Tests
  that disable the registration expect `ImproperlyConfigured`.
- **The sweep scales with held bookings in one schema, which is fine for
  Phase 1.** Phase 2 replaces it with `ScheduledJob` (ADR-009), created in the
  hold's transaction and cancelled on payment, so the work stays proportional
  to due jobs across all tenants.
- **"Expired within one minute" (FR-05 acceptance) depends on a scheduler.**
  Until cron or Celery runs `expire_holds`, a lapsed hold is only freed when a
  new hold in its window runs.
