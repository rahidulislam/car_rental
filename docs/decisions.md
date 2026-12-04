# Decisions

Short log of project decisions, newest first. Architecture decisions with
lasting design impact still get a full ADR in [adr/](adr/); this file links
to them and records smaller choices, including deviations from the AI company
team standards.

| Date | Decision | Why | Decided by |
| --- | --- | --- | --- |
| 2026-12-04 | Adopted Renten as an AI company team project, tier M. Keep the repo's own `CLAUDE.md`, `docs/code-standard.md` and `renten-*` skills as the rulebook; do not copy the generic team standards or agents into the repo. | The repo's rules already cover layering, tests, money, tenancy and Git flow in more detail than the team defaults. Two copies would drift. | Owner (approved adoption report) |
| 2026-12-04 | Keep the existing branch model: `claude/<type>-<name>` from `dev`, PR into `dev`, promote to `staging` and `main` only with the owner's yes. | Already in use and enforced by CI. | Owner (approved adoption report) |
| 2026-12-01 | ADR-012: context wiring, registered checks, Phase 1 hold expiry sweep. | See [adr/012](adr/012-context-wiring-and-hold-expiry.md). | Owner (merged PR 21) |
| 2026-11-30 | ADR-011: build Renten in this repo beside the legacy apps. | See [adr/011](adr/011-build-renten-in-existing-repo.md). | Owner (merged PR 15) |
