# Status

Last updated: 2026-12-05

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

## In progress

- Staff membership (plan task 4b), this PR: `renten.rental.staff` stores each
  user's role per company; `/manage/` now builds its actor from it instead of
  Django groups. First owner: `manage.py grant_role <email> owner`.
- `/manage/` dashboard (plan task 5): counter booking (FR-06) done: search
  free cars by trip, price with extras, find or register the customer by
  phone, confirm, and a booking page. Next: booking list, customers and KYC
  review, cars, pricing.

## Not started (Phase 1)

Payments (bKash, SSLCommerz), public booking site,
pickup/return (FR-07), calendar (FR-11), notifications (FR-12), amendments
(FR-08), Bangla UI, staging deploy. Order and estimates: [06-plan.md](06-plan.md).

## Waiting on the owner

See the questions in [risks.md](risks.md#open-questions-for-the-owner).
