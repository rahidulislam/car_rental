# ADR-011: Build Renten in the existing `car_rental` repository

- **Status:** Accepted (2026-11-30)
- **Supersedes:** the "new repository" recommendation in
  `docs/system-design.md` → "Roadmap ও migration" → "বর্তমান repo থেকে নতুন কাঠামোতে"

## Context

The system design recommends starting Renten in a new repository and archiving
`rahidulislam/car_rental`, because the 2020 code is small and has no production
data. This repository already has a working CI pipeline (Ruff, Black, Django
checks, missing-migration check, tests), the `dev` → `staging` → `main`
promotion branches and the engineering standard. The owner chose to keep them.

Several points in the design and the engineering standard needed one reading
so that every later PR follows the same plan.

## Decision

1. **Build here.** Renten is built in this repository. The new code lives
   beside the legacy apps (`accounts`, `car`, `booking`, `home`, `blog`) until
   each one is replaced.
2. **Legacy removal needs explicit approval.** Deleting a legacy app or
   untracking `db.sqlite3` is a destructive change. The PR that does it says so
   in its description and waits for the owner's yes.
3. **Package layout from day one; `django-tenants` in Phase 2.** New code uses
   the target layout under a single `renten/` package: `renten.platform`
   (future SHARED_APPS), `renten.rental` (future TENANT_APPS), `renten.shared`
   and `renten.api`. Phase 1 runs one tenant on PostgreSQL without
   `django-tenants`; Phase 2 installs it, following the roadmap. Never create a
   top-level `platform` package: it shadows Python's standard `platform`
   module.
4. **PostgreSQL is required** for all new work, locally (Docker) and in CI.
   The booking exclusion constraint (ADR-005) cannot be tested on SQLite.
5. **Tooling is additive.** The standard's Black and Ruff stay. The design's
   mypy (strict for `domain/` and services), pytest and import-linter are
   added, not swapped in.
6. **Promotion path.** The engineering standard governs: task branch → `dev`
   → `staging` → `main`. Read the design's "main-এ merge → staging" CI step as
   "merge to `staging` deploys staging; merge to `main` deploys production".
7. **Third-party credentials.** Payment and SMS work is built against fake
   adapters first (the gateway contract suite). Sandbox credentials come from
   the owner and are never committed.

## Consequences

- Phase 1 work is split into small PRs, each into `dev`, in this order:
  foundation (settings from the environment, PostgreSQL, the package
  skeleton, pytest, import-linter), then the shared kernel, fleet, pricing,
  customers and accounts, the booking engine, payments, notifications, the
  frontend, and the `/manage/` dashboard.
- The legacy apps and the new contexts coexist for a while, so URLs and
  templates must not collide. New public URLs follow the page specs in
  `docs/system-design.md`.
- The leaked legacy `SECRET_KEY` is retired when settings move to the
  environment.
