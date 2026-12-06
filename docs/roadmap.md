# Renten roadmap

Transcribed from the "Roadmap · ৪ ধাপ, ৩ গেট" diagram in the
[system design doc](https://claude.ai/artifact/6E9hhm6yGtcbBEvyjxrqdW), which
the markdown export in `docs/system-design.md` cannot include. Durations assume
one full-time developer.

The SaaS launches in four phases. Each phase ends only when its gate is passed.

| Phase | Duration | Scope | Gate to finish |
| --- | --- | --- | --- |
| 1. Core rental | ~8 weeks, one tenant | Fleet and pricing; booking engine; online payment through EPS (ADR-013); `/manage/` dashboard; Bangla UI and SMS | Gate 1: 50 real bookings at the pilot company, zero double bookings |
| 2. Multi-tenant | ~6 weeks | `django-tenants`; sign-up wizard; plans and limits; platform admin; subscription billing | Gate 2: 3 pilot tenants; isolation tests and pentest passed |
| 3. Public launch | ~4 weeks | Custom domains; marketing site; Nagad; audit log; help docs and support | Gate 3: first 10 paying tenants |
| 4. Growth | Ongoing | Public API and webhooks; Flutter app; driver app; Stripe and foreign markets | — |

Phase 1 is single-tenant on purpose: it proves the booking engine with one
real company first. The code still uses the `django-tenants` layout from day
one, so Phase 2 needs no rewrite
([ADR-011](adr/011-build-renten-in-existing-repo.md)).
