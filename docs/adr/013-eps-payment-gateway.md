# ADR-013: EPS is the Phase 1 online payment gateway

- **Status:** Accepted (owner, 2026-12-06)
- **Relates to:** ADR-004 (tenant's own merchant account), ADR-006 (outbox),
  ADR-012 (wiring); FR-05, FR-06, SR-06

## Context

The design and roadmap planned bKash and SSLCommerz as two Phase 1 gateways.
The owner chose EPS (Easy Payment System, eps.com.bd) instead. One EPS hosted
checkout offers bKash, Nagad, Rocket, OK Wallet, cards (Visa, Mastercard,
Amex) and internet banking, so one adapter covers what two would have.

EPS's merchant API (Integration Guide V4) has three calls: `GetToken`,
`InitializeEPS` and `CheckMerchantTransactionStatus`, each signed with an
`x-hash` header (Base64 HMAC-SHA512 under the merchant's hash key). It has
**no refund API**. Its IPN (server-to-server notice) is AES-encrypted with a
key and format the public docs leave unclear.

## Decision

1. **New `renten.rental.payments` context.** `GatewayAccount` holds the
   company's own merchant credentials, sealed with Fernet under
   `RENTEN_SECRETS_KEY` (`renten/shared/secrets.py`); only the last 4
   characters of the merchant id are kept in clear. `Payment` is one attempt;
   the database allows one pending and one succeeded payment per booking, and
   `merchant_txn_id` is unique (the idempotency key).
2. **Gateways behind `Checkout`** (`create_checkout`, `query_status`), with a
   registry in `payments/adapters/`. `FakeGateway` and `EpsGateway` pass the
   same contract tests; tests never touch the network (`httpx.MockTransport`).
   `Refundable` is not implemented: refunds are manual.
3. **Only verification settles.** The customer's return to
   `/payments/<id>/return/<success|fail|cancel>/` triggers
   `PaymentService.settle`, which calls `query_status` and ignores the query
   string EPS appends. The gateway call runs outside any transaction; payment,
   booking and outbox then change in one transaction under a row lock, so
   repeated returns, page polls and the reconciler are harmless.
4. **Reconciliation instead of IPN for now.** `manage.py reconcile_payments`
   (every 10 minutes until Celery) settles pending payments older than two
   minutes and gives up on unpaid ones after 24 hours. IPN can be added later
   as one more trigger for `settle` once EPS confirms its format and key.
5. **Late payments** (owner, 2026-12-06): a verified payment confirms its
   booking if the car is still free, even after the hold lapsed or expired
   (`EXPIRED -> CONFIRMED` joins the state machine for this case only). If the
   car was taken, the booking was already paid, or the amount differs, the
   payment becomes `REFUND_DUE`, a `payment.refund_due` event is published for
   staff, and the booking page shows the reason.
6. **Amount** (owner, 2026-12-06): Phase 1 charges the full payable amount
   (rental, driver, extras and deposit) through `domain.charge_amount()`, so a
   per-company advance percentage later changes one function.
7. **Who may start a payment:** new permission `payments.collect` for staff,
   manager and owner. Credentials are set with
   `manage.py set_gateway_account eps [--live]`, reading `EPS_*` environment
   variables, never command-line arguments.

## Consequences

- bKash direct, SSLCommerz and Nagad remain possible as further adapters;
  nothing in bookings changes for them.
- Staff must refund `REFUND_DUE` payments in the EPS merchant panel by hand.
- EPS requires customer email and address fields; counter customers often lack
  them, so the adapter sends the company's fallback email and neutral address
  values.
- Each rental company needs its own EPS merchant account (KYC). Without one,
  the counter offers cash only.
- `docs/system-design.md` still names SSLCommerz and bKash as the first
  gateways; this ADR supersedes that choice for Phase 1 until the design
  source is updated and re-exported.
