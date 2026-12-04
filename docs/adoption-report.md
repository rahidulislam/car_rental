# Adoption report: Renten

Date: 2026-12-04. Approved by the owner on 2026-12-04.
Live version: https://claude.ai/artifact/LzLf13Z4m9VZWrRdZk1AZk

## Summary

Health: yellow, 7 out of 10. The Phase 1 domain core is solid and CI is green,
but nothing a customer or staff member can use exists yet. 7 of 12 Phase 1 P0
requirements have their backend done; none has a screen. Payments, the
`/manage/` dashboard, the public booking site and notifications are not
started. The main gap is that the product cannot yet take a real booking end
to end, which Gate 1 needs.

## Stack as-is

Django 6.1, Python 3.14 (CI), PostgreSQL 17, modular monolith with the
`django-tenants` layout. New code in `renten/` (`config`, `shared`,
`rental/{fleet,pricing,customers,bookings}`; `platform` and `api` are empty
placeholders). Legacy 2020 apps (`accounts`, `car`, `booking`, `home`,
`blog`) still served. CI: Ruff, Black, strict mypy, import-linter, Django
checks including `--deploy`, missing-migrations check, fresh migrate, pytest.

## Health findings

- CI passed on the last three `dev` runs (PRs 19, 20, 21). The suite was not
  re-run locally for this report.
- No secrets in tracked code; `.env` ignored; KYC files in private storage.
- Legacy `db.sqlite3` is tracked and may hold 2020 user data (medium).
- `.idea/` and `.vscode/` tracked (low). Dependabot PRs 9 and 12 stale (low).
- `staging` and `main` hold only the 2020 app; no deployment exists.

## Standards gaps

| Gap | Severity | Fix |
| --- | --- | --- |
| No UI yet to check against UI/UX standards | High | Plan tasks 5 and 6 |
| Never promoted past `dev`; no deploy target | High | Plan task 10 |
| `db.sqlite3` tracked | Medium | Remove with owner's yes |
| No status, decisions, risks or plan files | Medium | This PR |
| Stale dependabot PRs | Low | Close |
| IDE folders tracked | Low | Untrack with yes |
| No PR template | Low | This PR |

## Setup

Tier M; repo `rahidulislam/car_rental`; branch model unchanged; repo rules
stay the source of truth (see [decisions.md](decisions.md)). Plan:
[06-plan.md](06-plan.md). Risks and owner questions: [risks.md](risks.md).
