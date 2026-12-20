# Plan: finish Phase 1

Approved with the adoption report on 2026-12-04. About 40 working days at one
developer's pace; estimates assume the owner's answers in [risks.md](risks.md)
arrive early. One branch per task group, PR into `dev`.

| # | Task | Requirement | Estimate | Depends on | State |
| --- | --- | --- | --- | --- | --- |
| 1 | Adoption: tracking docs, PR template; close stale PRs 9 and 12 | — | 0.5 day | — | Done (PR 23; stale PRs 9 and 12 still open) |
| 2 | Review and merge cancellation (draft PR 22), then amendments | FR-08 | 3 days | — | Cancellation done (PR 22); amendments not started |
| 3 | Settle the three PR 21 choices, record as an ADR | FR-05, FR-06 | 0.5 day | Owner's answers | Late payment settled (ADR-013); customer login and past walk-in pickups still waiting |
| 4a | Tailwind build (standalone CLI) and move `/manage/` onto it | NFR | 0.5 day | — | Done (PR 24) |
| 4b | Accounts context: staff membership and role per company, replacing the groups stopgap | SR | 1 day | — | Done (PR 25) |
| 4c | Retire legacy apps (ADR-014): public apps, templates, static, `db.sqlite3`; then new phone-based user in `renten.rental.accounts` | — | 2.5 days | Owner's yes (2026-12-06) | Done (PRs 29, 30, 32) |
| 4 | Payments: gateway interface, EPS (ADR-013), return pages, reconciliation | FR-05 | 5 days | EPS sandbox account | Done (PR 28); IPN waits on EPS |
| 5 | `/manage/` dashboard: fleet, pricing, counter booking, KYC check | FR-01, FR-03, FR-06, FR-09 | 8 days | — | In progress: shell, home page, Tailwind (PR 24); counter booking (PR 26); booking list (PR 27); cars, status, odometer and blocks (PR 44); car types with photos (PR 45), photos on Cloudflare R2 (this PR); next customers and KYC, pricing |
| 6 | Public booking site: search, car page, checkout, customer account | FR-02, FR-05 | 7 days | 3, 4 | In progress: trip search (PR 31) and Wagtail home page (PR 33) done; car page (PR 34) and guest checkout (PR 35), booking email (PR 36) and My bookings (PR 37) and per-IP rate limits (PR 38) and site frame (PR 39) and fuller home page (PR 40), information pages, slideshow and AI photos (PRs 41 to 43) done; customer login still open |
| 7 | Pickup and return check with final bill | FR-07 | 4 days | 5 | Not started |
| 8 | Calendar view of busy cars | FR-11 | 2 days | 5 | Not started |
| 9 | SMS and email notifications | FR-12 | 3 days | SMS gateway choice | In progress: booking confirmation email (PR 36, Amazon SES) and My bookings link done; SMS waits on the gateway choice |
| 10 | Bangla UI pass; promote `dev` to `staging`; deploy for the pilot | NFR | 4 days | Hosting choice | Not started |

Housekeeping, with the owner's yes: remove IDE folders from git. A security
review runs on task 4 (payments) and on KYC screens in task 5.
