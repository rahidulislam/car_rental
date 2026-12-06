# CLAUDE.md

## Project

This repo is being turned into **Renten**, a multi-tenant SaaS for
Bangladeshi rent-a-car companies: each company gets its own branded booking
site, fleet management and bKash/Nagad/card payments on a monthly
subscription. Renten is built **in this repo**
([ADR-011](docs/adr/011-build-renten-in-existing-repo.md)).

All code lives under `renten/` on Django 6.1 and PostgreSQL; project
configuration is in `renten/config/`. The 2020 apps are being retired
([ADR-014](docs/adr/014-retire-legacy-apps.md)): only the legacy `accounts`
app is left, as the user model, until the new `renten.rental.accounts` user
replaces it. Do not add code to it.

Current phase: **Phase 1, Core rental** (single tenant). See
[docs/roadmap.md](docs/roadmap.md).

## Skills: load the one for the area you touch

| Skill | Load when the task involves |
| --- | --- |
| `renten-workflow` | Starting a task, branches, commits, CI checks, PRs, promotion |
| `renten-architecture` | Where code goes: apps, layers, services, models, imports, ADRs |
| `renten-booking-engine` | Availability, holds, booking status, pricing, cancellation, amendments |
| `renten-payments` | Gateways, webhooks, refunds, outbox and events, invoices, VAT, billing |
| `renten-tenancy-security` | Tenants, domains, plans, roles and permissions, auth, KYC, secrets |
| `renten-frontend` | Templates, htmx, CSS and theming, i18n, accessibility, `/manage/` UI |

## Documents

- [docs/system-design.md](docs/system-design.md): full requirements and
  design, in Bengali. Requirement IDs (`FR-05`, `SR-02`, `NFR-04`) go in
  branch names, commits, PRs and tests. The live source with diagrams is
  https://claude.ai/artifact/6E9hhm6yGtcbBEvyjxrqdW. When the design changes,
  update the source and re-export this file in the same PR; never hand-edit
  the export.
- [docs/code-standard.md](docs/code-standard.md): engineering standard and
  quality gates.
- [docs/adr/](docs/adr/): decisions. ADR-001 to ADR-010 are in the system
  design's ADR log; new ones are files here.
- [docs/ui-design/](docs/ui-design/): customer-journey mockups.

## Always

- Branch `claude/<type>-<name>` from `origin/dev`; PR into `dev`.
- Run the CI checks before pushing: `ruff check .`, `black --check .`,
  `mypy`, `lint-imports`, Django `check` and `makemigrations --check`, and
  `pytest` (full commands and setup in the `renten-workflow` skill).
- Local services: `docker compose up -d db` (PostgreSQL 17 on port 5440);
  settings come from `.env` (copy `.env.example`).
- Money in integer paisa, timezone-aware half-open periods, UUID public IDs.
- No business logic in views; authorization and plan limits in services.
- Never commit secrets, `.env` or a database file.

## Team tracking

This repo is an AI company team project (tier M, adopted 2026-12-04). Start
each session by reading [docs/status.md](docs/status.md) and
[docs/06-plan.md](docs/06-plan.md). Keep them current in the same PR as the
work: update `status.md` and the plan's State column, log choices in
[docs/decisions.md](docs/decisions.md) (full ADRs still go in `docs/adr/`),
and risks or owner questions in [docs/risks.md](docs/risks.md). This repo's
own rules above win over generic team standards.

## Still open

The open questions at the end of `docs/system-design.md` (data-localisation
law, SMS gateway, merchant account, final product name, pilot companies).
Ask the owner before deciding any of them.
