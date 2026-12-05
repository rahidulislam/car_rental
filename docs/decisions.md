# Decisions

Short log of project decisions, newest first. Architecture decisions with
lasting design impact still get a full ADR in [adr/](adr/); this file links
to them and records smaller choices, including deviations from the AI company
team standards.

| Date | Decision | Why | Decided by |
| --- | --- | --- | --- |
| 2026-12-05 | `/manage/` roles come from Django groups named `owner`, `manager`, `staff` (superuser = owner), mapped through `DEFAULT_ROLE_PERMISSIONS`, until the accounts context stores roles as data. Users need `is_staff` and a role. | No accounts context yet; groups need no migration and are easy to replace. | Claude (in review, PR) |
| 2026-12-05 | The dashboard's "Booked this month" is the value of confirmed-or-later bookings by pickup date, without deposits, shown only to roles with `reports.view`. It is labelled as not cash collected. | Payments are not built, so no collected figure exists yet. | Claude (in review, PR) |
| 2026-12-05 | `/manage/` CSS is hand-written with the mockups' semantic tokens (`static/manage/manage.css`), no Tailwind build yet. Deviation from ADR-003 until a Tailwind build step is added. | Keeps the first screen free of a Node toolchain in CI; tokens carry over to Tailwind unchanged. | Claude (in review, PR) |
| 2026-12-05 | Skipped the team's 2-3 design options gate (uiux-design-standards §3) for `/manage/`: it follows the approved customer mockups' tokens and the system design's page spec. | The visual direction was already approved in `docs/ui-design/`; the owner can still ask for options. | Claude (in review, PR) |
| 2026-12-04 | Adopted Renten as an AI company team project, tier M. Keep the repo's own `CLAUDE.md`, `docs/code-standard.md` and `renten-*` skills as the rulebook; do not copy the generic team standards or agents into the repo. | The repo's rules already cover layering, tests, money, tenancy and Git flow in more detail than the team defaults. Two copies would drift. | Owner (approved adoption report) |
| 2026-12-04 | Keep the existing branch model: `claude/<type>-<name>` from `dev`, PR into `dev`, promote to `staging` and `main` only with the owner's yes. | Already in use and enforced by CI. | Owner (approved adoption report) |
| 2026-12-01 | ADR-012: context wiring, registered checks, Phase 1 hold expiry sweep. | See [adr/012](adr/012-context-wiring-and-hold-expiry.md). | Owner (merged PR 21) |
| 2026-11-30 | ADR-011: build Renten in this repo beside the legacy apps. | See [adr/011](adr/011-build-renten-in-existing-repo.md). | Owner (merged PR 15) |
