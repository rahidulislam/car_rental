# Decisions

Short log of project decisions, newest first. Architecture decisions with
lasting design impact still get a full ADR in [adr/](adr/); this file links
to them and records smaller choices, including deviations from the AI company
team standards.

| Date | Decision | Why | Decided by |
| --- | --- | --- | --- |
| 2026-12-05 | Authorization stays Renten's own: action-based permission codes and `authorize()` in `renten/shared/permissions.py`, with fixed roles (owner, manager, staff, editor, chauffeur). Django auth is used only for login, passwords and sessions; Django groups and model permissions are not used for authorization. A small accounts context will store each user's role per company (membership). Until it lands, `/manage/` maps Django groups named after the roles as a stopgap. Custom roles per company: later, by plan. | Django permissions are per table, not per action; Phase 2 needs a role per company; conditional rules (refund limits, own bookings only) live in services. The codes and `authorize()` already run in every service. | Owner (2026-12-05) |
| 2026-12-05 | The dashboard's "Booked this month" is the value of confirmed-or-later bookings by pickup date, without deposits, shown only to roles with `reports.view`. It is labelled as not cash collected. | Payments are not built, so no collected figure exists yet. | Owner (2026-12-05) |
| 2026-12-05 | Use Tailwind v4 (ADR-003) for `/manage/` and every later screen, built with the standalone Tailwind CLI so neither development nor CI needs Node. The design tokens become the Tailwind theme. `scripts/build_css.sh` pins the CLI version and checks its SHA-256; the compiled CSS is git-ignored and CI builds it. Done in PR 24, which replaced its first hand-written CSS. | Hand-written CSS would grow with every screen and cost more to move later. | Owner (2026-12-05) |
| 2026-12-05 | Skipped the team's 2-3 design options gate (uiux-design-standards §3) for `/manage/`: it follows the approved customer mockups' tokens and the system design's page spec, and each UI PR carries screenshots for the owner's review. The public booking site still gets options before it is built. | `/manage/` is an internal staff tool and the visual direction was already approved in `docs/ui-design/`. | Owner (2026-12-05) |
| 2026-12-04 | Adopted Renten as an AI company team project, tier M. Keep the repo's own `CLAUDE.md`, `docs/code-standard.md` and `renten-*` skills as the rulebook; do not copy the generic team standards or agents into the repo. | The repo's rules already cover layering, tests, money, tenancy and Git flow in more detail than the team defaults. Two copies would drift. | Owner (approved adoption report) |
| 2026-12-04 | Keep the existing branch model: `claude/<type>-<name>` from `dev`, PR into `dev`, promote to `staging` and `main` only with the owner's yes. | Already in use and enforced by CI. | Owner (approved adoption report) |
| 2026-12-01 | ADR-012: context wiring, registered checks, Phase 1 hold expiry sweep. | See [adr/012](adr/012-context-wiring-and-hold-expiry.md). | Owner (merged PR 21) |
| 2026-11-30 | ADR-011: build Renten in this repo beside the legacy apps. | See [adr/011](adr/011-build-renten-in-existing-repo.md). | Owner (merged PR 15) |
