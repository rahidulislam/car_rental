# Status

Last updated: 2026-12-18

**Phase:** 1, Core rental (single tenant). About half done on `dev`.
**Health:** CI green on `dev` (7093c07, 2026-12-01).
**Next gate:** Gate 1, 50 real bookings at a pilot company with zero double bookings.

## Done (merged to `dev`)

| PR | What | Requirements |
| --- | --- | --- |
| 14 | Django 6.1, pip, Ruff/Black CI | — |
| 15 | System design, ADR-011, roadmap, project skills | — |
| 16 | PostgreSQL, environment settings, `renten/` skeleton | — |
| 17 | Shared kernel: Money, DateRange, Clock, authorize, outbox, audit | — |
| 18 | Fleet: locations, categories, vehicles, maintenance blocks | FR-01, FR-10 |
| 19 | Pricing engine, rate plans, extras, policies | FR-03, FR-04 |
| 20 | Customers and KYC documents | FR-09 |
| 21 | Booking engine: holds, counter bookings, expiry | FR-02, FR-05, FR-06 |
| 22 | Cancellation with refund by policy | FR-08 |
| 23 | Team adoption: tracking docs, PR template | — |
| 24 | `/manage/` staff sign-in, shell and dashboard home; Tailwind v4 build | T11 |
| 25 | Staff membership: a role per company | SR |
| 26 | `/manage/` counter booking and booking page | FR-06 |
| 27 | `/manage/` booking list and search | T7 |
| 28 | Online payment through EPS (ADR-013) | FR-05 |
| 29 | Retire legacy public apps, templates, static, `db.sqlite3` (ADR-014) | — |
| 30 | New user model in `renten.rental.accounts`; legacy `accounts` deleted (ADR-014) | — |
| 31 | Customer trip search in Bengali and English | C1 |
| 32 | Email-first user: email required, phone optional | — |
| 33 | Wagtail home page in Bengali and English (`renten.rental.cms`) | FR-13 |
| 34 | Car page with trip price and rules | C2 |
| 35 | Guest checkout with online payment | C3, FR-05 |
| 36 | Booking confirmation email (Amazon SES) and the customer's booking page | FR-12 |
| 37 | My bookings by emailed link | FR-12 |
| 38 | Per-IP rate limits on public pages (Redis) | SR |
| 39 | Customer site frame: header, footer, dark mode, SPA-like page loads | C1 |
| 40 | Fuller home page and `load_demo` sample data | FR-13 |
| 41–43 | Information pages, home slideshow, AI placeholder photos and fixes | FR-13 |
| 44 | `/manage/` cars: list, add and edit, status, odometer, blocks | FR-01, FR-10 |

## In progress

- `/manage/` car types (this PR, FR-01): list with cars per type, add and
  correct a car type, and upload, replace or remove its photo. An uploaded
  photo replaces the AI placeholder on the customer site; without one the
  placeholder still shows. Production media storage is an owner decision
  (risks.md); the setting is pluggable. Next in plan task 5: customers and
  KYC review, then pricing; "Collected" on the dashboard.
- Customer site (design option A): all pages done (PRs 31 to 43); waiting
  on the owner's review.
- EPS follow-up: IPN once EPS confirms its format.

## Not started (Phase 1)

Pickup/return (FR-07), calendar (FR-11), SMS notifications (FR-12), amendments
(FR-08), Bangla UI for `/manage/`, staging deploy. Order and estimates: [06-plan.md](06-plan.md).

## Waiting on the owner

See the questions in [risks.md](risks.md#open-questions-for-the-owner).
