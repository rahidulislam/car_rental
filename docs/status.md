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

## In progress

- `/manage/` dashboard (plan task 5), first slice in this PR: staff sign-in,
  the dashboard shell and the home page (today's pickups and returns, fleet
  booked now, booked value this month, to-do list). Built on Tailwind v4
  (standalone CLI, owner decision 2026-12-05). Next: the accounts context
  for roles per company, then counter booking, booking list, customers and KYC review, cars,
  pricing.

## Not started (Phase 1)

Payments (bKash, SSLCommerz), public booking site,
pickup/return (FR-07), calendar (FR-11), notifications (FR-12), amendments
(FR-08), Bangla UI, staging deploy. Order and estimates: [06-plan.md](06-plan.md).

## Waiting on the owner

See the questions in [risks.md](risks.md#open-questions-for-the-owner).
