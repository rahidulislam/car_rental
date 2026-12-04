# Risks

Last updated: 2026-12-04. Product-level risks are also in the "Risks ও open
questions" section of [system-design.md](system-design.md).

| Risk | Impact | Severity | Mitigation | Owner |
| --- | --- | --- | --- | --- |
| No pilot company named yet | Gate 1 cannot start even when the code is ready | High | Pick 2 to 3 Dhaka companies; demo counter bookings early | Owner |
| bKash and SSLCommerz merchant accounts take weeks | Online payment step blocked | High | Apply now; counter and cash bookings work without them | Owner |
| `staging` and `main` never promoted; no hosting chosen | Nothing deployable for the pilot | High | Choose hosting; promote `dev` once the first screens land | Owner, then Claude |
| Parallel threads touching booking code | Merge conflicts, regressions | Medium | One booking task in flight at a time | Claude |
| Legacy `db.sqlite3` tracked in git, may hold 2020 user data | Privacy exposure if the repo is shared | Medium | Remove from git with the owner's yes | Owner decides |
| Stale dependabot PRs 9 and 12 against `main` | Noise, confusion | Low | Close them | Owner |
| `.idea/` and `.vscode/` tracked | Noise in diffs | Low | Untrack and ignore | Claude, with yes |

## Open questions for the owner

- [ ] Goal for now: finish Phase 1 to Gate 1 (assumed yes).
- [ ] Is anything running in production today, and where will staging be hosted?
- [ ] PR 21: must customers log in to book online?
- [ ] PR 21: may a late payment confirm a hold that has already expired?
- [ ] PR 21: should walk-in bookings with a pickup time in the past be refused?
- [ ] Which SMS gateway first?
- [ ] Which 2 to 3 pilot companies?
- [ ] Is the merchant account and trade licence ready for payments?
- [ ] Does the data-protection law require KYC images to stay in Bangladesh?
- [ ] Final product name and domain (`Renten` / `renten.app` assumed).
