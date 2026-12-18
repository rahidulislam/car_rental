# Risks

Last updated: 2026-12-06. Product-level risks are also in the "Risks ও open
questions" section of [system-design.md](system-design.md).

| Risk | Impact | Severity | Mitigation | Owner |
| --- | --- | --- | --- | --- |
| No pilot company named yet | Gate 1 cannot start even when the code is ready | High | Pick 2 to 3 Dhaka companies; demo counter bookings early | Owner |
| Each rental company needs its own EPS merchant account (KYC takes weeks) | Online payment blocked for that company | High | Apply early; counter and cash bookings work without it | Owner |
| EPS docs are thin; IPN format and key unclear; no refund API | A lost return could leave a payment unsettled; refunds are manual | Medium | Reconciliation job every 10 minutes; `REFUND_DUE` list on the booking page; test against the EPS sandbox before the pilot | Claude |
| `staging` and `main` never promoted; no hosting chosen | Nothing deployable for the pilot | High | Choose hosting; promote `dev` once the first screens land | Owner, then Claude |
| Parallel threads touching booking code | Merge conflicts, regressions | Medium | One booking task in flight at a time | Claude |
| Legacy `db.sqlite3` untracked (ADR-014) but still in git history | Privacy exposure if the repo is shared | Low | Scrub history only with the owner's yes (needs a force-push) | Owner decides |
| Stale dependabot PRs 9 and 12 against `main` | Noise, confusion | Low | Close them | Owner |
| `/cms/` (Wagtail admin) uses Django superuser and Wagtail's own permissions, not Renten roles | An editor role cannot be granted from `/manage/` yet; only a superuser can edit the site | Medium | Map Renten's owner and editor roles to Wagtail access in the accounts PR (ADR-014 step 2) | Claude |
| Per-IP limits on public pages are loose because mobile carriers share IPs (CGNAT); a determined attacker with many IPs can still hold cars | Fake holds could block cars for 15 minutes at a time | Low | Per-IP limits in Redis (pages, checkout, My bookings) plus at most 2 unpaid holds per phone number (`MAX_ACTIVE_HOLDS`); tighten or add a captcha if the pilot sees abuse | Claude |
| Booking email needs Amazon SES set up (domain verified, out of the SES sandbox, SMTP credentials) and `relay_outbox` in cron | Without them no confirmation email goes out; the booking page link is only on the payment result page | Medium | Owner sets up SES; deploy adds the cron job | Owner, then Claude |
| `.idea/` and `.vscode/` tracked | Noise in diffs | Low | Untrack and ignore | Claude, with yes |

## Open questions for the owner

- [ ] Goal for now: finish Phase 1 to Gate 1 (assumed yes).
- [ ] Is anything running in production today, and where will staging be hosted?
- [x] PR 21: must customers log in to book online? No: guest checkout with name, phone and email (2026-12-12).
- [x] PR 21: may a late payment confirm a hold that has already expired? Yes, if the car is still free (2026-12-06).
- [ ] PR 21: should walk-in bookings with a pickup time in the past be refused?
- [ ] Which SMS gateway first?
- [ ] Which 2 to 3 pilot companies?
- [ ] Is the merchant account and trade licence ready for payments?
- [ ] Does the data-protection law require KYC images to stay in Bangladesh?
- [ ] Where do uploaded photos (car types, CMS images) live in production? Recommended: Cloudflare R2 through `django-storages` (no download fees, 10 GB free, then about $0.015 per GB a month). Alternative: the server's own disk, served by Caddy, which needs backups and breaks with more than one server. Car photos are public, so the KYC data-location question does not apply.
- [ ] Final product name and domain (`Renten` / `renten.app` assumed).
- [ ] Before going live: replace the sample Terms, Refund and Privacy pages (and every [PLACEHOLDER]) with the company's own, ideally checked by a lawyer.
