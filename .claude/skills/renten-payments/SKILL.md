---
name: renten-payments
description: Use when working on payment gateways (EPS, SSLCommerz, bKash, Nagad, Stripe), checkout, payment webhooks or callbacks, refunds, reconciliation, the transactional outbox, domain events, invoices, VAT or subscription billing in the Renten car_rental repo.
---

# Renten payments, events and billing

Source: `docs/system-design.md` → "Payments ও বিলিং" and "ইভেন্ট contract ও
versioning".

## Two money flows

| Flow | Whose merchant account | Notes |
| --- | --- | --- |
| Customer → tenant (rentals) | The tenant's own (SR-06, ADR-004) | Renten never holds customer money. No gateway configured means "pay at counter" mode only. |
| Tenant → platform (subscription) | The platform's own | v1: monthly invoice + payment link via SMS and email; Stripe Billing for international tenants. Behind `BillingProvider`. |

Gateway credentials live in `GatewayAccount`, sealed with Fernet under
`RENTEN_SECRETS_KEY` (`renten/shared/secrets.py`); only `hint` (last 4 of the
merchant id) is clear. Set them with `manage.py set_gateway_account eps
[--live]`, which reads `EPS_*` environment variables. Never log or commit them;
use sandbox credentials supplied by the owner.

## Phase 1 gateway: EPS (ADR-013)

- One EPS hosted checkout covers bKash, Nagad, Rocket, cards and banking.
- Code: `renten/rental/payments/` (`domain.py`, `services.py`,
  `adapters/eps.py`, `adapters/fake.py`). Tests use `FakeGateway` or
  `tests/eps_stub.py` (`httpx.MockTransport`); never the network.
- EPS calls: `GetToken`, `InitializeEPS`, `CheckMerchantTransactionStatus`;
  `x-hash` = Base64(HMAC-SHA512(hash key, value)). No refund API, so
  `REFUND_DUE` payments are refunded by staff in the EPS panel.
- Phase 1 charges the full payable amount via `domain.charge_amount()`.
- Pending payments: `manage.py reconcile_payments` every 10 minutes.

## Gateway contract

```python
class Checkout(Protocol):
    code: str
    def create_checkout(self, payment: Payment, return_urls: ReturnUrls) -> CheckoutSession: ...
    def verify_callback(self, request: HttpRequest) -> GatewayEvent: ...
    def query_status(self, gateway_txn_id: str) -> GatewayStatus: ...

class Refundable(Protocol):
    def refund(self, payment: Payment, amount_paisa: int) -> RefundResult: ...

class Tokenizable(Protocol):
    def charge_saved(self, token: str, amount_paisa: int) -> GatewayStatus: ...
```

- A new gateway = one class + one line in the `payments/adapters/` registry,
  plus the shared contract test suite (same exceptions, same status mapping).
  `FakeGateway` passes the same suite and is what tests use.
- A gateway without a refund API implements only `Checkout`; the UI then
  offers a manual refund.

## Confirming a payment

1. Return URL today: `/payments/<payment_uuid>/return/<success|fail|cancel>/`.
   Server-to-server webhooks, when added: `/payments/webhook/<gateway>/<payment_uuid>/`,
   on a fixed host (`hooks.renten.app/<tenant>/...`) so domain changes don't break it.
2. Verify the signature or hash **and** re-confirm with the gateway's
   validation API. A browser redirect is never proof of payment.
3. `idempotency_key` = gateway + txn_id; a repeated event is a no-op.
4. In **one** DB transaction: Payment `SUCCEEDED` + Booking `CONFIRMED` +
   `OutboxEvent(BookingConfirmed)`.
5. An outbox relay sends SMS, email, audit entries and webhooks, with
   exponential backoff. Nothing external runs inside the transaction. Today
   it is `manage.py relay_outbox` from cron every minute (Celery later);
   `renten.rental.notifications` emails the customer on `booking.confirmed`
   (Amazon SES SMTP via Django `MAILERS`, one email per event).
6. A reconciliation job calls `query_status` on `PENDING` payments every 10
   minutes, so a lost webhook never strands a booking.
7. Payment after the hold expired: confirm if the vehicle is still free
   (`BookingService.confirm_paid`), otherwise `REFUND_DUE` plus a
   `payment.refund_due` event for staff (owner decision 2026-12-06).

## Domain events

```python
@event("booking.confirmed", version=1)
@dataclass(frozen=True)
class BookingConfirmedV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    booking_ref: str
    period_start: datetime
    period_end: datetime
    total_paisa: int
```

- Adding an optional field keeps the version. Removing, renaming or changing
  meaning = a new version, published alongside the old one for 180 days.
- Each event's JSON Schema is committed; CI fails on a breaking change.
- Tenant webhooks: HMAC `X-Renten-Signature`, at-least-once, backoff up to
  24 h.

## Invoices and VAT (ADR-008)

- Tax rules are data (`TaxRate`, `TaxProfile`), never code.
- An issued `Invoice` is immutable; a correction is a new credit note.
- Invoice numbers come from `InvoiceSequence` with `select_for_update()`
  (gapless). Never a PostgreSQL sequence, because rollbacks leave gaps.
- `Charge` lines carry net, tax and gross in paisa. The deposit is not
  revenue and gets a separate receipt.
- VAT rates and the legal invoice format are open questions; confirm them
  with the owner before hard-coding any rate.
