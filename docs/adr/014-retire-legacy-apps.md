# ADR-014: Retire the legacy 2020 apps

- **Status:** Accepted (2026-12-06)
- **Amends:** [ADR-011](011-build-renten-in-existing-repo.md) point 1 ("the
  new code lives beside the legacy apps until each one is replaced")

## Context

ADR-011 kept the 2020 apps (`accounts`, `car`, `booking`, `home`, `blog`)
beside the new `renten/` code until each one was replaced. By PR 28 the new
code covers fleet, pricing, customers, bookings, payments and the `/manage/`
dashboard, and a CTO review on 2026-12-06 found the coexistence now hurts:

- The legacy `/reservation/` page wrote `booking.BookingCar` rows that the
  new booking engine never sees, so a public booking could take a car the
  engine holds (a second booking system in the same database).
- `/` still served the 2020 Bootstrap home page, which the public site
  redesign needs to replace.
- `AUTH_USER_MODEL` is the legacy `accounts.User`, so the design's
  `accounts` context had to be called `staff`, and every new user-related
  model depends on a 2020 model that the design replaces with a phone-based
  user. Swapping the user model is cheap only while there is no production
  data.
- `blog` was not even installed; the root `templates/`, the 7.9 MB legacy
  `static/` bundle and `django-crispy-forms` served only the old pages.

## Decision

Retire all five legacy apps in two PRs, with the owner's yes (2026-12-06):

1. **Public apps (this ADR's first PR).** Delete `blog`, `home`, `car`,
   `booking`, the legacy `accounts` views, forms and URLs, the root
   `templates/`, the legacy files in `static/`, `django-crispy-forms` and
   `crispy-bootstrap4`, and untrack `db.sqlite3`. Until the public storefront
   lands, `/` redirects to `/manage/`. The legacy `accounts` app stays only
   as the user model.
2. **User model (next PR).** A new phone-based `User` in
   `renten.rental.accounts` (label `accounts`), with the staff membership and
   roles moved in from `renten.rental.staff`. `AUTH_USER_MODEL` is swapped
   and the affected migrations start fresh, so development databases are
   recreated once.

The public booking site is built as a new interface context,
`renten.rental.storefront`, mounted at `/`, calling services only, and
sharing the Tailwind tokens in `assets/css/renten.css` with `/manage/`.
`renten.rental.cms` stays reserved for Wagtail content later.

## Consequences

- `dev` has no public booking pages until the first storefront page merges.
  `dev` is not deployed, and no page is safer than one that ignores holds.
- Existing development databases keep the old `car_*`, `booking_*` and
  `home_*` tables until they are recreated in the user-model PR; nothing
  reads them.
- The user-model PR resets migrations: `staff` migrations are replaced by a
  fresh `accounts` `0001_initial`, so every development database is dropped
  and recreated once (`migrate`, then `create_user` and `grant_role`, then
  any seed or gateway commands such as `set_gateway_account eps`).
- The user model (owner decision, 2026-12-06, migration `0002_email_login`):
  email required and unique ignoring case, phone optional and unique when
  set (E.164), `name`, `preferred_language` (default Bangla). Staff sign in
  with email or phone. Email first because a required phone would need an
  SMS provider to verify sign-ups, which costs money; walk-in customers stay
  phone-keyed `customers.Customer` records and need no account. Without the legacy signup page, accounts are
  made with `manage.py create_user` until a team screen exists in
  `/manage/`.
- `db.sqlite3` is no longer tracked but remains in git history. Scrubbing
  history needs a force-push and is a separate owner decision.
- `main` and `staging` still hold the 2020 app until `dev` is promoted.
