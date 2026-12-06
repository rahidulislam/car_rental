---
name: renten-architecture
description: Use when adding or changing a Django app, model, service, repository, view, form, API endpoint or module import in the Renten car_rental repo, or when deciding where new code belongs.
---

# Renten code architecture

A modular monolith: one Django codebase, one bounded context per app, four
layers inside each. Source: `docs/system-design.md` → "Code architecture ও
SOLID"; decisions in `docs/adr/`.

## Where code goes

| Layer | Files | Does | Never does |
| --- | --- | --- | --- |
| Interface | `views.py`, `api/`, `forms.py`, templates | Validate HTTP/htmx input, call one service, render | Business rules, ORM queries |
| Application | `services.py` | One use case per function or class; owns `transaction.atomic`; writes outbox events; calls `authorize()` and `Entitlements.require()` | HTML, `request` objects |
| Domain | `domain/` (dataclasses, enums, rules) | Pricing, state transitions, cancellation policy; pure and fast to unit test | Import Django |
| Infrastructure | `models.py`, `repositories.py`, `adapters/` | ORM, gateways, SMS, storage | Business decisions |

## Package layout (ADR-011)

```text
renten/
  config/      settings (base/dev/prod/test from env), urls_public, urls_tenant
  platform/    future SHARED_APPS: tenants, billing, entitlements
  rental/      future TENANT_APPS: fleet, pricing, customers, bookings,
               drivers, payments, notifications, reports, cms, manage
  shared/      kernel: Money, DateRange, outbox, audit, i18n, permissions
  api/         DRF v1: serializers + service calls only
```

Always `renten.platform`; a top-level `platform` package shadows the standard
library. The legacy 2020 apps are retired (ADR-014); only the legacy `accounts` app
remains, as the user model, until `renten.rental.accounts` replaces it. The
public booking site is `renten.rental.storefront` (views and templates only).

## Import rules (checked by import-linter in CI)

- `renten.rental.*` must not import `renten.platform.*`, except the public
  functions of `renten.platform.entitlements`.
- A context never imports another context's `models`; use its `services` or
  subscribe to its events. Foreign keys use the string form
  (`"fleet.VehicleCategory"`), and IDs are resolved through the other
  context's services (`fleet.services.category_pk`). Each pair gets an
  import-linter contract (`allow_indirect_imports`, tests exempted via
  `ignore_imports`).
- `domain/` has no Django imports.
- Dependencies point one way: upstream contexts publish events and never
  import downstream ones. When upstream must ask downstream (fleet asking
  bookings), it defines a `Protocol` plus `register_…()`; downstream
  registers in `AppConfig.ready`, and missing registration fails closed
  (ADR-012). Services take collaborators as optional constructor arguments;
  there is no `shared/container.py`.

## Shared kernel (`renten/shared/`)

Use these instead of writing your own:

| Need | Use |
| --- | --- |
| An amount of money | `money.Money` (int paisa; no implicit rounding) |
| A period | `periods.DateRange` (aware, half-open, non-empty); `ranges.to_tstzrange()` / `from_tstzrange()` for the database |
| The current time | inject `clock.Clock`; `FixedClock` in tests |
| A permission check | `permissions.authorize(actor, permissions.BOOKINGS_REFUND)`; services take one `actor: Actor` (`.permissions` and `.ref`) |
| Who acted | `actor.ref`, an `actors.ActorRef` (`ActorRef.system("job")` for jobs) |
| A missing record | raise `errors.NotFound`; other refusals subclass `errors.DomainError` |
| An actor in tests | `testing.actor_with(permissions.FLEET_MANAGE)` |
| An event | `outbox.events.event` on a frozen dataclass, `outbox.services.publish()` inside `transaction.atomic()` |
| Reacting to an event | `outbox.handlers.subscribe(name, version)`, registered from your app's `AppConfig.ready`; dedupe on `event_id` |
| An uploaded file | `uploads.sanitise_document()`; private files in `storages["kyc"]` (`storage.PrivateFileSystemStorage`) |
| An audit entry | `audit.services.record_audit()` in the same transaction as the change |

`money`, `periods`, `clock`, `actors`, `errors`, `permissions`, `testing`
and every `renten.rental.<context>.domain` must not import Django
(import-linter). Wiring is ADR-012: no `shared/container.py`; a
composition root, if needed, lives in `renten/config`.

## Coding rules

- Money is `Money(paisa: int)`. Never float, never `Decimal` taka in new code.
- Datetimes are timezone-aware; periods are half-open `[start, end)` ranges
  (`tstzrange` in the database).
- Every model exposes a UUID public ID; URLs never contain sequential PKs.
- State is a `status` field with an explicit state machine, not booleans.
- Services take collaborators in their constructor (`Clock`, other
  services, later `PaymentGateway`, `Notifier`), defaulting to the real
  implementation; tests pass fakes (ADR-012).
- New behaviour is additive: a new class registered in a registry (gateway,
  SMS sender, pricing rule, Wagtail block), a new field, event or feature
  flag. Do not change existing public interfaces.
- Migrations expand → deploy → contract: a column rename or removal spans at
  least two releases.
- A consequential decision gets a new `docs/adr/NNN-title.md` (Context ·
  Decision · Consequences · Status). Old ADRs are never deleted, only marked
  `Superseded by ADR-0xx`.
- Types: mypy strict for `domain/` and `services`.
