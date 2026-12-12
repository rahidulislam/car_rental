---
name: renten-tenancy-security
description: Use when working on tenants, django-tenants, schemas, domains or custom domains, plans and limits, roles and permissions, authentication or OTP, KYC documents, file uploads, secrets, settings or security headers in the Renten car_rental repo.
---

# Renten multi-tenancy, RBAC and security

A leak between tenants ends the business. Source: `docs/system-design.md` →
"Multi-tenancy (ADR-001)", "Security ও RBAC", "Plans ও limits", "কাস্টম
ডোমেইন lifecycle".

## Tenancy

- Schema-per-tenant with `django-tenants` on PostgreSQL. Platform data
  (Tenant, Domain, Plan, Subscription, PlatformUser) lives in `public`.
- Phase 1 runs a single tenant without `django-tenants`; code already follows
  the SHARED (`renten.platform`) / TENANT (`renten.rental`) split (ADR-011).
- Resolution: request host → `Domain` table → `search_path`. The API also
  accepts an `X-Tenant` header. Celery tasks always carry `schema_name`.
- An unknown host returns 404 even though `ALLOWED_HOSTS = ['*']`.
  `SESSION_COOKIE_DOMAIN = None`, never `.renten.app`.
- Customer accounts are per tenant: the same phone number at two companies
  means two separate accounts.
- Every feature needs a cross-tenant test: tenant A's staff requesting
  tenant B's booking ID by URL or API gets 404, plus an audit entry (NFR-04).

## Authorization

| Permission | Owner | Manager | Staff | Editor | Chauffeur |
| --- | --- | --- | --- | --- | --- |
| View/create bookings | ✓ | ✓ | ✓ | — | own |
| Hold a car for online payment (`bookings.hold_online`; also the public site's guest actor) | ✓ | ✓ | ✓ | — | — |
| Pickup/return | ✓ | ✓ | ✓ | — | — |
| Refunds | ✓ | ✓ (up to a limit) | — | — | — |
| Vehicles and pricing | ✓ | ✓ | — | — | — |
| KYC review | ✓ | ✓ | ✓ | — | — |
| Reports | ✓ | ✓ | — | — | — |
| Website content | ✓ | ✓ | — | ✓ | — |
| Payment credentials, domains, billing, staff | ✓ | — | — | — | — |

- Users and staff roles live in `renten.rental.accounts` (ADR-014). `User`
  signs in with its required, case-insensitively unique email or its
  optional E.164 phone, unique when set (`shared.phones.normalise_phone`,
  `PhoneOrEmailBackend`). Email first: no SMS provider needed for sign-up.
  `Membership`: user, role, status. Phase 1 roles are fixed
  (`accounts.domain.Role` → permission set in
  `shared.permissions`); `StaffService.actor_for(user)` builds the `Actor`
  for the interface layer; `accounts.services.online_guest()` is the public
  site's guest-checkout actor (`ONLINE_GUEST_PERMISSIONS`: hold and pay only).
  Django auth only authenticates: superuser and
  `is_staff` grant nothing in `/manage/`. The company always keeps one active
  owner. Custom roles per company come later, by plan.
- Roles are data (`Role` → permission set). Every public service method
  starts with `authorize(actor, "bookings.refund")`. Never check permissions
  only in views, so web and API share one rule.
- Plan limits: `Entitlements.require("vehicles")` in services. Limits live in
  `Plan.limits` (data). A downgrade hides extra vehicles; it never deletes
  them.

## Security controls

- Secrets come from environment variables or a secret manager, never the
  repo. CI runs secret scanning (`gitleaks`). The legacy `SECRET_KEY` is
  leaked; never reuse it.
- Auth: customers use mobile OTP (4 wrong attempts → 15-minute lock). Staff
  and platform admins must use TOTP 2FA.
- Rate-limit OTP, login, the availability API and webhooks (Redis, per IP +
  tenant).
- Gateway credentials and NID numbers are encrypted at field level. KYC
  files go in a private bucket under `<schema>/...` and are served only by
  15-minute signed URLs.
- Uploads: check MIME type and size (max 10 MB); re-encode images to strip
  EXIF.
- Headers: CSP with nonces (htmx), HSTS, `SameSite=Lax` cookies, CSRF (htmx
  sends `X-CSRFToken`).
- Built for KYC (`renten/rental/customers`): uploads go through
  `renten.shared.uploads.sanitise_document()` (type from content, 10 MB read
  cap, 40 MP cap, images re-encoded to JPEG without EXIF; PDFs kept as is)
  into `storages["kyc"]` (`PrivateFileSystemStorage`: no URL; prod needs
  `KYC_STORAGE_ROOT`). Store the storage key, not a `FileField`.
- Personal data stays out of the append-only audit log and out of error
  messages: IDs and statuses only, never names, phones, reasons or files.
  `str()` of a personal-data model returns its public ID.
- Impersonation is platform-support only, audit-logged, and ends after 30
  minutes.
- Dependencies: Dependabot + `pip-audit`.

## Custom domains (Phase 3)

The `<slug>.renten.app` subdomain always exists. A custom domain is verified
by TXT `_renten-verify` + CNAME/A, then TLS is issued on demand by Caddy,
which asks `/internal/tls-allowed/` (200 only for VERIFIED/ACTIVE domains).
Non-primary hosts 301 to the primary.
