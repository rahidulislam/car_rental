# CLAUDE.md

Guidance for Claude Code (and other contributors) working in this repository.

## What this project is

The target product is **Renten**, a multi-tenant SaaS for Bangladeshi rent-a-car
companies: each company gets its own branded booking site, fleet management and
bKash/Nagad/card payments on a monthly subscription.

The code in this repo today is the original 2020 single-company Django app
(apps `accounts`, `car`, `booking`, `home`, `blog`), upgraded to Django 6.1. It
is the starting point, not the target architecture.

## Source of truth

Read these before designing or implementing anything:

| Document | What it governs |
| --- | --- |
| [docs/system-design.md](docs/system-design.md) | Requirements (FR-xx, SR-xx, NFR-xx), use cases, page specs, domain model, booking engine, payments, architecture, security, plans, roadmap, ADRs. Written in Bengali. |
| [docs/code-standard.md](docs/code-standard.md) | Engineering standards, quality gates and the Git/PR workflow. |
| [docs/ui-design/](docs/ui-design/) | Customer-journey mockups (home, cars, car detail, checkout, confirmation, my bookings, login, mobile). |

The system design's live source is
https://claude.ai/artifact/6E9hhm6yGtcbBEvyjxrqdW. Its diagrams are only there.
If the design changes, update that doc and re-export `docs/system-design.md`
in the same PR. Reference requirement IDs (for example `FR-05`, `NFR-04`) in
branch names, commit messages, PRs and tests.

## Git workflow

- Promotion path: `main` <- `staging` <- `dev` <- task branch.
- Start every task on a fresh branch from the latest `origin/dev`, named
  `claude/<type>-<name>`: `feature`, `fix`, `refactor` or `docs`.
- Never commit directly to `dev`, `staging` or `main`. Never force-push,
  rewrite published history, or merge without the user's explicit approval.
- Open the PR into `dev`. Promote `dev` -> `staging` -> `main` only when asked.
- Pick the branch name before the first push: renaming a pushed branch
  closes its open PR.

## Commands

Python 3.14, dependencies via pip:

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
```

The same checks CI runs (`.github/workflows/ci.yml`), all required to pass:

```bash
ruff check .
black --check .
python manage.py check --fail-level WARNING
python manage.py makemigrations --check --dry-run
python manage.py test
```

Do not run `migrate` or `runserver` against the tracked `db.sqlite3` unless the
user asks; tests use their own database.

## Design rules that every change must follow

These come from the system design ("Code architecture ও SOLID", "Booking
engine", "Security ও RBAC", "Architecture review ও extensibility").

- **Layers.** Interface (`views.py`, `api/`, `forms.py`, templates) calls only
  services. Services (`services.py`) hold one use case each and own the
  transaction boundary. `domain/` is framework-free (no Django imports).
  Infrastructure (`models.py`, `repositories.py`, `adapters/`) makes no
  business decisions. No ORM queries in views.
- **Bounded contexts.** One context never touches another's models, only its
  services or events. `rental.*` must not import `platform.*` except
  `platform.entitlements`.
- **Money** is always integer paisa (`Money(paisa: int)`), never float.
- **Time** is always timezone-aware; periods are half-open `[start, end)`
  ranges.
- **Public IDs** are UUIDs; never expose sequential PKs in URLs.
- **Bookings** have a `status` driven only by `BookingStateMachine.transition()`.
  Double booking is prevented by a PostgreSQL exclusion constraint, not
  application code. Prices are frozen in `price_snapshot`; changes are
  `BookingAmendment` records, never overwrites.
- **Payments.** A redirect is never proof of payment; only a verified,
  idempotent webhook (or reconciliation) confirms a booking. Side effects go
  through the transactional outbox.
- **Authorization** happens in services (`authorize(actor, "bookings.refund")`),
  not views, so web and API share the same rules. Plan limits are checked with
  `Entitlements.require(...)` in services.
- **Tenant isolation** is non-negotiable: every feature needs cross-tenant
  tests.
- **Secrets** come from the environment or a secret manager, never the repo.
- **Extensibility.** Additive first; migrations expand -> contract over at
  least two releases; new features behind a feature flag; consequential
  decisions get a new ADR in `docs/adr/NNN-title.md`.

## Decisions still open

Confirm these with the user before acting on them:

- The design's roadmap says to build Renten in a **new repository** and
  archive this one. Until the user decides, work continues here.
- The target stack (PostgreSQL, `django-tenants`, Wagtail, Tailwind v4 + htmx,
  Celery + Redis) is not installed yet. The app still runs on SQLite.
- The open questions at the end of `docs/system-design.md` (data-localisation
  law, SMS gateway, merchant account, final product name, pilot companies).
