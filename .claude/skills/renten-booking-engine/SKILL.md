---
name: renten-booking-engine
description: Use when working on availability search, vehicle holds, bookings, booking status, pricing or quotes, cancellations, refunds by policy, booking amendments, vehicle blocks, chauffeur assignments or scheduled expiry jobs in the Renten car_rental repo (FR-02 to FR-11).
---

# Renten booking engine

The database, not application code, prevents double booking. Source:
`docs/system-design.md` → "Booking engine" and "Domain model".

## Model shape

- A customer chooses a **VehicleCategory** ("Toyota Noah or similar"); a
  booking holds one specific **Vehicle**, which staff may swap before pickup.
- `Booking.period` is a `tstzrange`, half-open `[start, end)`.
- Status changes only through `BookingStateMachine.transition()`. Any step
  not listed below (for example `EXPIRED` → `CONFIRMED`) raises. Every step
  writes an audit entry and an outbox event. The allowed steps are:

  | From | To | Trigger |
  | --- | --- | --- |
  | (online booking) | `HELD` | hold created; vehicle held for 15 min |
  | (counter booking) | `CONFIRMED` | staff confirms (FR-06) |
  | `HELD` | `CONFIRMED` | verified payment webhook |
  | `HELD` | `EXPIRED` | hold time passed without payment |
  | `CONFIRMED` | `CANCELLED` | cancellation; refund by policy |
  | `CONFIRMED` | `PICKED_UP` | KYC verified + pickup inspection |
  | `PICKED_UP` | `RETURNED` | return inspection; charges calculated |
  | `RETURNED` | `CLOSED` | charges deducted, deposit balance refunded |

  Only `HELD`, `CONFIRMED` and `PICKED_UP` block the vehicle.
- `price_snapshot` stores the `Quote` at booking time. Later rate-plan changes
  never alter existing bookings.

## No overlap: the exclusion constraint (ADR-005)

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE bookings_booking ADD CONSTRAINT no_overlap
  EXCLUDE USING gist (vehicle_id WITH =, buffered_period WITH &&)
  WHERE (status IN ('HELD','CONFIRMED','PICKED_UP'));
```

- `buffered_period` = period plus the tenant's cleaning buffer (default 2 h).
- `VehicleBlock` (maintenance) and chauffeur `Assignment` use the same kind
  of constraint.
- Test it against real PostgreSQL. SQLite cannot enforce it.

## Bookings versus fleet blocks (open until the booking PR)

The exclusion constraints are per table, so nothing yet stops a booking and
a `VehicleBlock` overlapping. The booking PR must close both gaps:

- `FleetService.block_vehicle` locks the `Vehicle` row (`SELECT ... FOR
  UPDATE`). A hold must take the same lock and recheck blocks, and blocking
  must refuse (or flag) a period that overlaps an active booking.
- Retiring or putting a vehicle `IN_SERVICE` does not yet check its future
  bookings.
- Customers: a hold (and a counter booking) must refuse a blacklisted
  customer; today only `CustomerService.check_ready_for_pickup()` does
  (identity, licence for self-drive, blacklist, judged on the pickup date).
  Pass `needs_licence = (service is SELF_DRIVE)`; bookings store
  `customers.services.customer_pk()`.
- Availability starts from `FleetService.unblocked_vehicle_ids(category,
  period)` and adds the booking `NOT EXISTS` check.

## Hold (FR-05)

```python
@transaction.atomic
def hold(self, req: HoldRequest) -> Booking:
    self.entitlements.require("bookings_per_month")
    quote = self.pricing.quote(req)
    for vehicle_id in self.availability.free_vehicles(req.category_id, req.period):
        try:
            with transaction.atomic():   # savepoint: a failed INSERT poisons the outer transaction
                return self.repo.create_held(req, vehicle_id, quote,
                                             expires_at=self.clock.now() + HOLD_TTL)
        except OverlapError:             # lost the race on this vehicle
            continue
    raise NoVehicleAvailable(req.category_id, req.period)
```

- The hold lasts 15 minutes (tenant setting). In the same transaction, create
  `ScheduledJob(kind="expire_hold", run_at=hold_expires_at)`; cancel the job
  on payment. A dispatcher selects due jobs `FOR UPDATE SKIP LOCKED`.
- Counter bookings (FR-06) use the same service; only the payment step
  differs.

## Pricing (PricingEngine)

1. Pick the highest-priority `RatePlan` for the period (season beats normal).
2. Base = the cheapest combination of monthly, weekly and daily rates.
3. Then + chauffeur, + extras, − coupon. The deposit is a separate line and is
   not revenue.
4. The result is an immutable `Quote`. Each step is a `PricingRule`
   (Strategy); a new rule is a new class, not an edit.

Built (`renten/rental/pricing`): `PricingService(clock).quote(QuoteRequest)`
returns a `Quote`; store `quote.to_snapshot()` (schema 1, integer paisa) as
`price_snapshot` and read it back with `Quote.from_snapshot()`. Rules in
`pricing/domain/rules.py`; add one to `DEFAULT_RULES` or pass a rule list to
`PricingEngine`. Current choices, pending the owner:

- Rental days = started 24-hour periods, minimum 1, maximum 365; a pricing
  month is 30 days.
- The plan valid at pickup prices the whole rental, even across a season end.
- The driver price is `RatePlan.chauffeur_daily_paisa` (per day).
- Not built yet: weekend rates, coupons (FR-16), refund amounts and VAT. All
  need a rounding rule for dividing money, which `Money` deliberately lacks.
- `quote.payable` includes the deposit; `quote.revenue` does not.

## Cancellation and amendments

- Cancellation rules are tenant data, for example
  `[{"hours_before": 48, "refund_pct": 100}, {"hours_before": 24, "refund_pct": 50}, {"hours_before": 0, "refund_pct": 0}]`.
  Show the refund before confirming. The deposit is always refunded in full.
- Changes never overwrite a booking. Each one is a `BookingAmendment` with
  its own quote and price difference. Lock the booking row with
  `select_for_update()`. Booking total = snapshot + the sum of amendment
  differences.

## Acceptance tests to keep green

- Two simultaneous holds on the last free vehicle → exactly one `HELD`; the
  other raises `NoVehicleAvailable`.
- 15 minutes pass without payment → `EXPIRED` within 1 minute and the vehicle
  is free again.
- A category with 2 vehicles, 1 booked → search shows "1 available", p95 <
  300 ms.
- Rules 48 h/100 % and 24 h/50 %, cancelled 30 h before → 50 % of the rental
  plus the full deposit is refunded.
